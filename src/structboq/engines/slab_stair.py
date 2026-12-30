"""RC Slab (cast-in-place / precast plank) and RC Stair calculation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict

from ..core.models import ProjectSettings, SlabItem, StairItem


@dataclass
class SlabResult:
    """Detailed net takeoff quantities for one SlabItem."""

    code: str
    floor_level: str
    description: str
    slab_type: str
    count: int
    total_area_m2: float = 0.0
    concrete_m3: float = 0.0
    formwork_m2: float = 0.0
    precast_plank_m2: float = 0.0
    wiremesh_type: str = ""
    wiremesh_m2: float = 0.0
    rebar_lengths_m: Dict[str, float] = field(default_factory=dict)
    rebar_weights_net_kg: Dict[str, float] = field(default_factory=dict)

    @property
    def total_rebar_net_kg(self) -> float:
        return sum(self.rebar_weights_net_kg.values())


@dataclass
class StairResult:
    """Detailed net takeoff quantities for one StairItem."""

    code: str
    description: str
    count: int
    slope_length_m: float = 0.0
    concrete_m3: float = 0.0
    formwork_m2: float = 0.0
    rebar_lengths_m: Dict[str, float] = field(default_factory=dict)
    rebar_weights_net_kg: Dict[str, float] = field(default_factory=dict)

    @property
    def total_rebar_net_kg(self) -> float:
        return sum(self.rebar_weights_net_kg.values())


def calculate_slab(item: SlabItem, settings: ProjectSettings) -> SlabResult:
    """Calculate quantities for cast-in-place RC slab or precast plank + topping slab."""
    n = max(0, int(item.count))
    area_each = max(0.0, item.effective_area_m2())
    total_area = area_each * n

    if item.area_override_m2 > 0:
        eff_w = math.sqrt(area_each)
        eff_l = eff_w
    else:
        eff_w = max(0.0, float(item.width_m))
        eff_l = max(0.0, float(item.length_m))
    perimeter_each = 2.0 * (eff_w + eff_l)

    rebar_lengths: Dict[str, float] = {}
    precast_plank_m2 = 0.0
    wiremesh_m2 = 0.0
    wiremesh_type = ""

    if item.slab_type == "precast_plank":
        precast_plank_m2 = total_area
        topping_t = max(0.0, float(item.topping_thick_m))
        concrete_m3 = total_area * topping_t
        # Only edge formwork around topping + plank edge
        edge_h = max(0.0, float(item.thickness_m)) + topping_t
        formwork_m2 = perimeter_each * edge_h * n
        wiremesh_type = item.wiremesh_type
        wiremesh_m2 = total_area
    else:
        t = max(0.0, float(item.thickness_m))
        concrete_m3 = total_area * t
        bottom_fw = total_area if item.include_bottom_formwork else 0.0
        formwork_m2 = bottom_fw + perimeter_each * t * n

        layers = max(1, int(item.rebar_layers))
        if item.rebar_x_size and item.rebar_x_spacing_m > 0 and eff_w > 0 and eff_l > 0:
            spec_x = settings.get_rebar(item.rebar_x_size)
            dia_x = (spec_x.diameter_mm / 1000.0) if spec_x else 0.010
            bars_x = math.floor(eff_l / item.rebar_x_spacing_m) + 1
            cut_x = eff_w + 2.0 * settings.hook_d * dia_x
            rebar_lengths[item.rebar_x_size] = (
                rebar_lengths.get(item.rebar_x_size, 0.0) + bars_x * cut_x * layers * n
            )
        if item.rebar_y_size and item.rebar_y_spacing_m > 0 and eff_w > 0 and eff_l > 0:
            spec_y = settings.get_rebar(item.rebar_y_size)
            dia_y = (spec_y.diameter_mm / 1000.0) if spec_y else 0.010
            bars_y = math.floor(eff_w / item.rebar_y_spacing_m) + 1
            cut_y = eff_l + 2.0 * settings.hook_d * dia_y
            rebar_lengths[item.rebar_y_size] = (
                rebar_lengths.get(item.rebar_y_size, 0.0) + bars_y * cut_y * layers * n
            )

    rebar_weights: Dict[str, float] = {}
    for size, length_m in rebar_lengths.items():
        spec = settings.get_rebar(size)
        if spec:
            rebar_weights[size] = length_m * spec.weight_per_m

    return SlabResult(
        code=item.code,
        floor_level=item.floor_level,
        description=item.description,
        slab_type=item.slab_type,
        count=n,
        total_area_m2=total_area,
        concrete_m3=concrete_m3,
        formwork_m2=formwork_m2,
        precast_plank_m2=precast_plank_m2,
        wiremesh_type=wiremesh_type,
        wiremesh_m2=wiremesh_m2,
        rebar_lengths_m=rebar_lengths,
        rebar_weights_net_kg=rebar_weights,
    )


def calculate_stair(item: StairItem, settings: ProjectSettings) -> StairResult:
    """Calculate concrete, formwork, and reinforcement for an RC stair + landing."""
    n = max(0, int(item.count))
    w = max(0.0, float(item.stair_width_m))
    run = max(0.0, float(item.flight_run_m))
    rise = max(0.0, float(item.flight_rise_m))
    waist = max(0.0, float(item.waist_thick_m))
    risers = max(1, int(item.num_risers))
    landing_area = max(0.0, float(item.landing_area_m2))
    landing_t = max(0.0, float(item.landing_thick_m))

    slope_len = math.hypot(run, rise)

    # Concrete: waist slab + triangular steps + landing
    waist_vol = slope_len * w * waist
    tread = run / risers
    riser_h = rise / risers
    steps_vol = 0.5 * tread * riser_h * w * risers
    landing_vol = landing_area * landing_t
    concrete_m3 = (waist_vol + steps_vol + landing_vol) * n

    # Formwork: soffit (flight + landing) + riser faces + 2 sides of flight
    soffit_fw = slope_len * w + landing_area
    riser_fw = rise * w
    side_fw = 2.0 * slope_len * (waist + 0.5 * riser_h)
    formwork_m2 = (soffit_fw + riser_fw + side_fw) * n

    # Rebar
    rebar_lengths: Dict[str, float] = {}
    layers = 2 if item.double_layer else 1
    landing_len = (landing_area / w) if w > 0 else 0.0

    if item.main_bar_size and item.main_bar_spacing_m > 0 and w > 0:
        spec_m = settings.get_rebar(item.main_bar_size)
        dia_m = (spec_m.diameter_mm / 1000.0) if spec_m else 0.012
        bars_main = math.floor(w / item.main_bar_spacing_m) + 1
        bar_len = slope_len + landing_len + 2.0 * settings.hook_d * dia_m
        rebar_lengths[item.main_bar_size] = (
            rebar_lengths.get(item.main_bar_size, 0.0) + bars_main * bar_len * layers * n
        )

    if item.dist_bar_size and item.dist_bar_spacing_m > 0 and (slope_len + landing_len) > 0:
        spec_d = settings.get_rebar(item.dist_bar_size)
        dia_d = (spec_d.diameter_mm / 1000.0) if spec_d else 0.009
        bars_dist = math.floor((slope_len + landing_len) / item.dist_bar_spacing_m) + 1
        bar_len = w + 2.0 * settings.hook_d * dia_d
        rebar_lengths[item.dist_bar_size] = (
            rebar_lengths.get(item.dist_bar_size, 0.0) + bars_dist * bar_len * layers * n
        )

    rebar_weights: Dict[str, float] = {}
    for size, length_m in rebar_lengths.items():
        spec = settings.get_rebar(size)
        if spec:
            rebar_weights[size] = length_m * spec.weight_per_m

    return StairResult(
        code=item.code,
        description=item.description,
        count=n,
        slope_length_m=slope_len,
        concrete_m3=concrete_m3,
        formwork_m2=formwork_m2,
        rebar_lengths_m=rebar_lengths,
        rebar_weights_net_kg=rebar_weights,
    )
