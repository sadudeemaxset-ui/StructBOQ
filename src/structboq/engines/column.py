"""RC Column and Pedestal calculation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict

from ..core.models import ColumnItem, ProjectSettings


@dataclass
class ColumnResult:
    """Detailed net takeoff quantities for one ColumnItem."""

    code: str
    floor_level: str
    description: str
    count: int
    concrete_m3: float = 0.0
    formwork_m2: float = 0.0
    rebar_lengths_m: Dict[str, float] = field(default_factory=dict)
    rebar_weights_net_kg: Dict[str, float] = field(default_factory=dict)

    @property
    def total_rebar_net_kg(self) -> float:
        return sum(self.rebar_weights_net_kg.values())


def calculate_column(item: ColumnItem, settings: ProjectSettings) -> ColumnResult:
    """Calculate concrete, formwork, main bars (with lap/dowel), and stirrups for a column."""
    n = max(0, int(item.count))
    w = max(0.0, float(item.width_m))
    d = max(0.0, float(item.depth_m))
    h = max(0.0, float(item.height_m))
    cover = max(0.0, float(item.concrete_cover_m))

    concrete_m3 = w * d * h * n
    formwork_m2 = 2.0 * (w + d) * h * n

    rebar_lengths: Dict[str, float] = {}

    def _add_main_bars(bar_size: str, bar_count: int) -> None:
        if not bar_size or bar_count <= 0 or h <= 0:
            return
        spec = settings.get_rebar(bar_size)
        dia_m = (spec.diameter_mm / 1000.0) if spec else 0.012
        lap_len = (settings.lap_splice_d * dia_m) if item.include_lap_splice else 0.0
        dowel_len = max(0.0, item.dowel_hook_m) if item.include_footing_dowel else 0.0
        bar_len = h + lap_len + dowel_len
        rebar_lengths[bar_size] = rebar_lengths.get(bar_size, 0.0) + bar_len * bar_count * n

    _add_main_bars(item.main_bar_size, item.main_bar_count)
    _add_main_bars(item.main_bar2_size, item.main_bar2_count)

    # Stirrups (closed rectangular + optional inner cross-tie)
    if item.stirrup_size and item.stirrup_spacing_m > 0 and h > 0 and w > 0 and d > 0:
        num_stirrups = math.floor(h / item.stirrup_spacing_m) + 1
        core_w = max(0.05, w - 2.0 * cover)
        core_d = max(0.05, d - 2.0 * cover)
        outer_len = 2.0 * (core_w + core_d) + settings.stirrup_hook_m
        inner_len = (max(core_w, core_d) + settings.stirrup_hook_m) if item.has_inner_tie else 0.0
        total_stirrup_len = num_stirrups * (outer_len + inner_len) * n
        rebar_lengths[item.stirrup_size] = (
            rebar_lengths.get(item.stirrup_size, 0.0) + total_stirrup_len
        )

    rebar_weights: Dict[str, float] = {}
    for size, length_m in rebar_lengths.items():
        spec = settings.get_rebar(size)
        if spec:
            rebar_weights[size] = length_m * spec.weight_per_m

    return ColumnResult(
        code=item.code,
        floor_level=item.floor_level,
        description=item.description,
        count=n,
        concrete_m3=concrete_m3,
        formwork_m2=formwork_m2,
        rebar_lengths_m=rebar_lengths,
        rebar_weights_net_kg=rebar_weights,
    )
