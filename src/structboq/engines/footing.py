"""Footing, pile, lean concrete, sand bed, and earthwork calculation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict

from ..core.models import FootingItem, ProjectSettings


@dataclass
class FootingResult:
    """Detailed net takeoff quantities for one FootingItem."""

    code: str
    description: str
    count: int
    excavation_m3: float = 0.0
    backfill_m3: float = 0.0
    sand_bed_m3: float = 0.0
    lean_concrete_m3: float = 0.0
    concrete_m3: float = 0.0
    formwork_m2: float = 0.0
    pile_type: str = ""
    pile_count_total: int = 0
    pile_length_total_m: float = 0.0
    # Rebar net length (m) keyed by bar size e.g. {"DB16": 124.5}
    rebar_lengths_m: Dict[str, float] = field(default_factory=dict)
    rebar_weights_net_kg: Dict[str, float] = field(default_factory=dict)

    @property
    def total_rebar_net_kg(self) -> float:
        return sum(self.rebar_weights_net_kg.values())


def calculate_footing(item: FootingItem, settings: ProjectSettings) -> FootingResult:
    """Calculate earthwork, lean, sand, concrete, formwork, piles, and rebar for a footing."""
    n = max(0, int(item.count))
    w = max(0.0, float(item.width_m))
    l = max(0.0, float(item.length_m))
    t = max(0.0, float(item.thickness_m))
    cover = max(0.0, float(item.concrete_cover_m))

    # Concrete & formwork (net)
    concrete_m3 = w * l * t * n
    formwork_m2 = 2.0 * (w + l) * t * n

    # Lean concrete & sand bed (+0.10 m margin each side)
    pad_w = w + 0.20 if w > 0 else 0.0
    pad_l = l + 0.20 if l > 0 else 0.0
    lean_m3 = pad_w * pad_l * max(0.0, item.lean_thick_m) * n
    sand_m3 = pad_w * pad_l * max(0.0, item.sand_thick_m) * n

    # Excavation & backfill
    ws = max(0.0, item.excav_working_space_m)
    excav_w = w + 2.0 * ws if w > 0 else 0.0
    excav_l = l + 2.0 * ws if l > 0 else 0.0
    excav_m3 = excav_w * excav_l * max(0.0, item.excav_depth_m) * n
    backfill_m3 = max(0.0, excav_m3 - concrete_m3 - lean_m3 - sand_m3)

    # Piles
    pile_count_total = 0
    pile_length_total_m = 0.0
    pile_type = ""
    if item.pile_enabled and item.pile_count_per_footing > 0 and item.pile_length_m > 0:
        pile_type = item.pile_type
        pile_count_total = n * int(item.pile_count_per_footing)
        pile_length_total_m = pile_count_total * float(item.pile_length_m)

    # Rebar mat (X and Y directions with upturned end hooks inside footing thickness)
    rebar_lengths: Dict[str, float] = {}
    layers = max(1, int(item.rebar_layers))
    hook_vertical = max(0.10, t - 2.0 * cover)

    if item.rebar_x_size and item.rebar_x_spacing_m > 0 and w > 0 and l > 0:
        eff_span_for_count = max(0.0, l - 2.0 * cover)
        bars_x = math.floor(eff_span_for_count / item.rebar_x_spacing_m) + 1
        cut_len_x = max(0.0, w - 2.0 * cover) + 2.0 * hook_vertical
        rebar_lengths[item.rebar_x_size] = (
            rebar_lengths.get(item.rebar_x_size, 0.0) + bars_x * cut_len_x * layers * n
        )

    if item.rebar_y_size and item.rebar_y_spacing_m > 0 and w > 0 and l > 0:
        eff_span_for_count = max(0.0, w - 2.0 * cover)
        bars_y = math.floor(eff_span_for_count / item.rebar_y_spacing_m) + 1
        cut_len_y = max(0.0, l - 2.0 * cover) + 2.0 * hook_vertical
        rebar_lengths[item.rebar_y_size] = (
            rebar_lengths.get(item.rebar_y_size, 0.0) + bars_y * cut_len_y * layers * n
        )

    rebar_weights: Dict[str, float] = {}
    for size, length_m in rebar_lengths.items():
        spec = settings.get_rebar(size)
        if spec:
            rebar_weights[size] = length_m * spec.weight_per_m

    return FootingResult(
        code=item.code,
        description=item.description,
        count=n,
        excavation_m3=excav_m3,
        backfill_m3=backfill_m3,
        sand_bed_m3=sand_m3,
        lean_concrete_m3=lean_m3,
        concrete_m3=concrete_m3,
        formwork_m2=formwork_m2,
        pile_type=pile_type,
        pile_count_total=pile_count_total,
        pile_length_total_m=pile_length_total_m,
        rebar_lengths_m=rebar_lengths,
        rebar_weights_net_kg=rebar_weights,
    )
