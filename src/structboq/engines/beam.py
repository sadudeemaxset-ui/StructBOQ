"""RC Beam calculation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict

from ..core.models import BeamItem, ProjectSettings


@dataclass
class BeamResult:
    """Detailed net takeoff quantities for one BeamItem."""

    code: str
    floor_level: str
    description: str
    count: int
    total_length_m: float = 0.0
    concrete_m3: float = 0.0
    formwork_m2: float = 0.0
    rebar_lengths_m: Dict[str, float] = field(default_factory=dict)
    rebar_weights_net_kg: Dict[str, float] = field(default_factory=dict)

    @property
    def total_rebar_net_kg(self) -> float:
        return sum(self.rebar_weights_net_kg.values())


def calculate_beam(item: BeamItem, settings: ProjectSettings) -> BeamResult:
    """Calculate concrete, formwork, continuous/extra longitudinal bars, and stirrups."""
    n = max(0, int(item.count))
    w = max(0.0, float(item.width_m))
    d = max(0.0, float(item.depth_m))
    length = max(0.0, float(item.length_m))
    cover = max(0.0, float(item.concrete_cover_m))
    total_length_m = length * n

    concrete_m3 = w * d * total_length_m
    bottom_w = w if item.include_bottom_formwork else 0.0
    formwork_m2 = (2.0 * d + bottom_w) * total_length_m

    rebar_lengths: Dict[str, float] = {}

    def _add_continuous(bar_size: str, bar_count: int) -> None:
        if not bar_size or bar_count <= 0 or length <= 0:
            return
        spec = settings.get_rebar(bar_size)
        dia_m = (spec.diameter_mm / 1000.0) if spec else 0.012
        std_len = spec.standard_length_m if spec else 10.0
        # Number of lap splices along continuous length
        num_laps = max(0, math.floor((length - 0.001) / std_len))
        lap_extra = num_laps * settings.lap_splice_d * dia_m
        # End anchorage hooks (2 ends)
        end_hooks = 2.0 * settings.hook_d * dia_m
        bar_len = length + lap_extra + end_hooks
        rebar_lengths[bar_size] = rebar_lengths.get(bar_size, 0.0) + bar_len * bar_count * n

    def _add_extra(bar_size: str, bar_count: int, ratio: float, with_hooks: bool) -> None:
        if not bar_size or bar_count <= 0 or length <= 0 or ratio <= 0:
            return
        spec = settings.get_rebar(bar_size)
        dia_m = (spec.diameter_mm / 1000.0) if spec else 0.012
        hook_extra = (2.0 * settings.hook_d * dia_m) if with_hooks else 0.0
        bar_len = length * ratio + hook_extra
        rebar_lengths[bar_size] = rebar_lengths.get(bar_size, 0.0) + bar_len * bar_count * n

    _add_continuous(item.top_bar_size, item.top_bar_count)
    _add_continuous(item.bot_bar_size, item.bot_bar_count)
    _add_continuous(item.side_bar_size, item.side_bar_count)
    _add_extra(item.extra_top_size, item.extra_top_count, item.extra_top_ratio, with_hooks=True)
    _add_extra(item.extra_bot_size, item.extra_bot_count, item.extra_bot_ratio, with_hooks=False)

    # Stirrups
    if item.stirrup_size and item.stirrup_spacing_m > 0 and length > 0 and w > 0 and d > 0:
        num_stirrups = math.floor(length / item.stirrup_spacing_m) + 1
        core_w = max(0.05, w - 2.0 * cover)
        core_d = max(0.05, d - 2.0 * cover)
        stirrup_len = 2.0 * (core_w + core_d) + settings.stirrup_hook_m
        rebar_lengths[item.stirrup_size] = (
            rebar_lengths.get(item.stirrup_size, 0.0) + num_stirrups * stirrup_len * n
        )

    rebar_weights: Dict[str, float] = {}
    for size, length_m in rebar_lengths.items():
        spec = settings.get_rebar(size)
        if spec:
            rebar_weights[size] = length_m * spec.weight_per_m

    return BeamResult(
        code=item.code,
        floor_level=item.floor_level,
        description=item.description,
        count=n,
        total_length_m=total_length_m,
        concrete_m3=concrete_m3,
        formwork_m2=formwork_m2,
        rebar_lengths_m=rebar_lengths,
        rebar_weights_net_kg=rebar_weights,
    )
