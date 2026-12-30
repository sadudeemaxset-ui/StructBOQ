"""1D Rebar Cutting Stock Optimizer (10m Standard Bars) & Offcut Reuse Marker.

Engineering rules enforced:
1. Standard stock bar length (default 10.0 m): a short offcut (e.g., 1.0 m left after cutting
   a 9.0 m bar) can NEVER be spliced to form a longer piece (e.g., 5.0 m). Instead, it can
   ONLY be reused for a shorter piece (<= remaining length, e.g., <= 1.0 m).
2. Pieces longer than 10.0 m are split into full 10.0 m bars + a lap-spliced tail segment
   (adding 40d lap length per splice) so every individual cut piece fits within 10.0 m.
3. Uses Best-Fit Decreasing (BFD) bin packing to minimize waste while marking every
   reused offcut (`reused_from_offcut=True` with its source element) and tagging remaining
   offcuts as either usable (`>= 0.50 m` with suggested reuse points) or scrap (`< 0.50 m`).
4. Computes full-bar purchase weight (`full_bars_count * 10m * kg/m`), total leftover
   length (m), and total leftover weight (kg) per bar diameter and project-wide.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict, List, Optional, Tuple

from ..core.models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    Project,
    ProjectSettings,
    SlabItem,
    StairItem,
)

USABLE_OFFCUT_MIN_M = 0.50  # Offcuts >= 0.50 m are marked as reusable


@dataclass
class CutDemand:
    """Required individual rebar cut pieces extracted from one structural element group."""

    bar_size: str
    element_code: str
    element_label: str  # e.g. "คาน B2"
    role_name: str  # e.g. "เหล็กบนตลอดแนว"
    cut_length_m: float  # cut length of 1 piece (<= standard_length_m)
    qty_per_unit: int  # pieces per 1 element unit
    unit_count: int  # number of element units (e.g. 10 beams)
    total_qty: int  # qty_per_unit * unit_count


@dataclass
class PlacedCut:
    """One cut piece placed onto a 10m stock bar."""

    element_code: str
    element_label: str
    role_name: str
    length_m: float
    reused_from_offcut: bool = False
    offcut_source_label: str = ""  # e.g. "เศษจาก คาน B2 (เหลือ 1.23 ม.)"


@dataclass
class StockBarPlan:
    """One physical 10m stock bar with its list of placed cuts and remaining offcut."""

    bar_index: int
    bar_size: str
    stock_length_m: float
    cuts: List[PlacedCut] = field(default_factory=list)
    used_length_m: float = 0.0
    leftover_m: float = 0.0
    leftover_status: str = "scrap"  # "none" | "usable_offcut" | "scrap"
    leftover_tag: str = ""  # Suggested reuse tag if usable_offcut

    def pattern_signature(self) -> Tuple[Tuple[str, str, float, bool], ...]:
        return tuple(
            (c.element_code, c.role_name, round(c.length_m, 3), c.reused_from_offcut)
            for c in self.cuts
        )


@dataclass
class CuttingPatternGroup:
    """Identical 10m stock bar cutting plans grouped together for readable schedules."""

    pattern_no: int
    bar_size: str
    stock_length_m: float
    repeat_count: int
    sample_bar: StockBarPlan
    total_leftover_m: float
    total_leftover_kg: float


@dataclass
class OffcutReuseRecord:
    """Record tracking an offcut that was successfully reused in another element."""

    bar_size: str
    source_label: str
    offcut_before_m: float
    target_label: str
    used_length_m: float
    remaining_after_m: float
    repeat_count: int = 1


@dataclass
class RebarSizeCuttingSummary:
    """Complete 10m cutting stock summary for a single rebar diameter (e.g., DB16)."""

    bar_size: str
    grade: str
    weight_per_m: float
    stock_length_m: float

    # Net demand (exact cut lengths summed)
    total_cut_pieces: int
    net_length_m: float
    net_weight_kg: float

    # Full 10m stock bars purchased
    full_bars_count: int
    full_bars_length_m: float
    full_bars_weight_kg: float

    # Leftover (full bars - net)
    leftover_length_m: float
    leftover_weight_kg: float
    actual_waste_pct: float

    # Leftover breakdown: usable offcuts (>= 0.50m) vs scrap (< 0.50m)
    usable_offcut_count: int
    usable_offcut_length_m: float
    usable_offcut_weight_kg: float
    scrap_length_m: float
    scrap_weight_kg: float

    # Offcuts automatically reused inside this project
    reused_offcut_pieces: int
    reused_offcut_length_m: float
    reused_offcut_weight_kg: float

    patterns: List[CuttingPatternGroup] = field(default_factory=list)
    reuse_records: List[OffcutReuseRecord] = field(default_factory=list)
    bars: List[StockBarPlan] = field(default_factory=list)


@dataclass
class ProjectCuttingReport:
    """Project-wide 10m rebar cutting optimization report across all bar sizes."""

    by_size: Dict[str, RebarSizeCuttingSummary] = field(default_factory=dict)
    total_full_bars: int = 0
    total_full_bars_length_m: float = 0.0
    total_full_bars_weight_kg: float = 0.0
    total_net_length_m: float = 0.0
    total_net_weight_kg: float = 0.0
    total_leftover_length_m: float = 0.0
    total_leftover_weight_kg: float = 0.0
    total_usable_offcut_length_m: float = 0.0
    total_usable_offcut_weight_kg: float = 0.0
    total_scrap_length_m: float = 0.0
    total_scrap_weight_kg: float = 0.0
    total_reused_pieces: int = 0
    total_reused_length_m: float = 0.0
    total_reused_weight_kg: float = 0.0


def _split_long_piece(
    length_m: float, stock_len_m: float, lap_len_m: float
) -> List[float]:
    """Split a piece longer than stock_len_m into full stock bars + lap-spliced remainder."""
    if length_m <= stock_len_m + 1e-6:
        return [min(length_m, stock_len_m)]
    pieces: List[float] = []
    remaining = length_m
    while remaining > stock_len_m + 1e-6:
        pieces.append(stock_len_m)
        # Continuing onto next bar requires adding lap splice overlap
        remaining = remaining - stock_len_m + lap_len_m
    if remaining > 1e-4:
        pieces.append(remaining)
    return pieces


def _suggest_offcut_tag(bar_size: str, leftover_m: float) -> Tuple[str, str]:
    """Classify leftover length and attach a Thai marking tag for site reuse."""
    if leftover_m < 0.005:
        return ("none", "ตัดลงตัวพอดี (ไม่เหลือเศษ)")
    if leftover_m < USABLE_OFFCUT_MIN_M:
        return ("scrap", f"เศษทิ้ง ({leftover_m:.2f} ม.)")

    if bar_size.startswith("RB"):
        if leftover_m >= 1.20:
            return ("usable_offcut", f"🏷 ทำเครื่องหมายเก็บ ({leftover_m:.2f} ม.) → ทำเหล็กปลอกคาน/เสา หรือเหล็กกันร้าว")
        return ("usable_offcut", f"🏷 ทำเครื่องหมายเก็บ ({leftover_m:.2f} ม.) → ทำเหล็กปลอกเสา / เหล็กปลอกรัดกลาง")

    if leftover_m >= 2.50:
        return ("usable_offcut", f"🏷 ทำเครื่องหมายเก็บ ({leftover_m:.2f} ม.) → ใช้ทำเหล็กเสริมพิเศษคาน / เหล็กพื้น / เหล็กเสาตอม่อ")
    if leftover_m >= 1.20:
        return ("usable_offcut", f"🏷 ทำเครื่องหมายเก็บ ({leftover_m:.2f} ม.) → ใช้ทำเหล็กตะแกรงฐานราก / เหล็กเสริมพิเศษหัวเสา")
    return ("usable_offcut", f"🏷 ทำเครื่องหมายเก็บ ({leftover_m:.2f} ม.) → ใช้ทำเหล็กหนวดกุ้ง / เหล็กเสียบเดือย / เหล็กงอขอ")


def extract_project_cut_demands(project: Project) -> List[CutDemand]:
    """Extract every individual cut piece demand from all RC elements in the project."""
    s = project.settings
    demands: List[CutDemand] = []

    def _spec_meta(size: str) -> Tuple[float, float]:
        sp = s.get_rebar(size)
        if sp:
            return (sp.diameter_mm / 1000.0, sp.standard_length_m)
        return (0.012, 10.0)

    def _push(
        bar_size: str,
        code: str,
        elem_label: str,
        role_name: str,
        piece_len_m: float,
        qty_per_unit: int,
        unit_count: int,
    ) -> None:
        if not bar_size or piece_len_m <= 1e-4 or qty_per_unit <= 0 or unit_count <= 0:
            return
        dia_m, stock_len = _spec_meta(bar_size)
        lap_m = s.lap_splice_d * dia_m
        segments = _split_long_piece(piece_len_m, stock_len, lap_m)
        # Group equal segments
        seg_counts: Dict[float, int] = {}
        for seg in segments:
            key = round(seg, 4)
            seg_counts[key] = seg_counts.get(key, 0) + 1
        for seg_len, mult in seg_counts.items():
            q_unit = qty_per_unit * mult
            demands.append(
                CutDemand(
                    bar_size=bar_size,
                    element_code=code,
                    element_label=elem_label,
                    role_name=role_name,
                    cut_length_m=seg_len,
                    qty_per_unit=q_unit,
                    unit_count=unit_count,
                    total_qty=q_unit * unit_count,
                )
            )

    # 1. Footings
    for f in project.footings:
        n = max(0, int(f.count))
        w, l, t = max(0.0, f.width_m), max(0.0, f.length_m), max(0.0, f.thickness_m)
        cover = max(0.0, f.concrete_cover_m)
        layers = max(1, int(f.rebar_layers))
        hook_v = max(0.10, t - 2.0 * cover)
        if f.rebar_x_size and f.rebar_x_spacing_m > 0 and w > 0 and l > 0:
            bars_x = math.floor(max(0.0, l - 2.0 * cover) / f.rebar_x_spacing_m) + 1
            cut_x = max(0.0, w - 2.0 * cover) + 2.0 * hook_v
            _push(f.rebar_x_size, f.code, f"ฐานราก {f.code}", "ตะแกรงแกน X", cut_x, bars_x * layers, n)
        if f.rebar_y_size and f.rebar_y_spacing_m > 0 and w > 0 and l > 0:
            bars_y = math.floor(max(0.0, w - 2.0 * cover) / f.rebar_y_spacing_m) + 1
            cut_y = max(0.0, l - 2.0 * cover) + 2.0 * hook_v
            _push(f.rebar_y_size, f.code, f"ฐานราก {f.code}", "ตะแกรงแกน Y", cut_y, bars_y * layers, n)

    # 2. Columns & Pedestals
    for c in project.columns:
        n = max(0, int(c.count))
        w, d, h = max(0.0, c.width_m), max(0.0, c.depth_m), max(0.0, c.height_m)
        cover = max(0.0, c.concrete_cover_m)
        for role, bsize, bcnt in (
            ("เหล็กยืนหลัก", c.main_bar_size, c.main_bar_count),
            ("เหล็กยืนชุด 2", c.main_bar2_size, c.main_bar2_count),
        ):
            if bsize and bcnt > 0 and h > 0:
                dia_m, _ = _spec_meta(bsize)
                lap = (s.lap_splice_d * dia_m) if c.include_lap_splice else 0.0
                dowel = max(0.0, c.dowel_hook_m) if c.include_footing_dowel else 0.0
                _push(bsize, c.code, f"เสา {c.code}", role, h + lap + dowel, bcnt, n)
        if c.stirrup_size and c.stirrup_spacing_m > 0 and h > 0 and w > 0 and d > 0:
            num_st = math.floor(h / c.stirrup_spacing_m) + 1
            core_w = max(0.05, w - 2.0 * cover)
            core_d = max(0.05, d - 2.0 * cover)
            outer = 2.0 * (core_w + core_d) + s.stirrup_hook_m
            _push(c.stirrup_size, c.code, f"เสา {c.code}", "เหล็กปลอก", outer, num_st, n)
            if c.has_inner_tie:
                inner = max(core_w, core_d) + s.stirrup_hook_m
                _push(c.stirrup_size, c.code, f"เสา {c.code}", "ปลอกรัดกลาง", inner, num_st, n)

    # 3. RC Beams
    for b in project.beams:
        n = max(0, int(b.count))
        w, d, length = max(0.0, b.width_m), max(0.0, b.depth_m), max(0.0, b.length_m)
        cover = max(0.0, b.concrete_cover_m)
        for role, bsize, bcnt in (
            ("เหล็กบนตลอดแนว", b.top_bar_size, b.top_bar_count),
            ("เหล็กล่างตลอดแนว", b.bot_bar_size, b.bot_bar_count),
            ("เหล็กข้างคาน", b.side_bar_size, b.side_bar_count),
        ):
            if bsize and bcnt > 0 and length > 0:
                dia_m, _ = _spec_meta(bsize)
                end_hooks = 2.0 * s.hook_d * dia_m
                # Pass length + end_hooks; _push handles splitting if > 10m with lap splices
                _push(bsize, b.code, f"คาน {b.code}", role, length + end_hooks, bcnt, n)
        if b.extra_top_size and b.extra_top_count > 0 and b.extra_top_ratio > 0 and length > 0:
            dia_m, _ = _spec_meta(b.extra_top_size)
            cut_et = length * b.extra_top_ratio + 2.0 * s.hook_d * dia_m
            _push(b.extra_top_size, b.code, f"คาน {b.code}", "เหล็กพิเศษบน", cut_et, b.extra_top_count, n)
        if b.extra_bot_size and b.extra_bot_count > 0 and b.extra_bot_ratio > 0 and length > 0:
            cut_eb = length * b.extra_bot_ratio
            _push(b.extra_bot_size, b.code, f"คาน {b.code}", "เหล็กพิเศษล่าง", cut_eb, b.extra_bot_count, n)
        if b.stirrup_size and b.stirrup_spacing_m > 0 and length > 0 and w > 0 and d > 0:
            num_st = math.floor(length / b.stirrup_spacing_m) + 1
            core_w = max(0.05, w - 2.0 * cover)
            core_d = max(0.05, d - 2.0 * cover)
            st_len = 2.0 * (core_w + core_d) + s.stirrup_hook_m
            _push(b.stirrup_size, b.code, f"คาน {b.code}", "เหล็กปลอกคาน", st_len, num_st, n)

    # 4. Cast-in-place Slabs
    for sl in project.slabs:
        if sl.slab_type == "precast_plank":
            continue
        n = max(0, int(sl.count))
        area_each = max(0.0, sl.effective_area_m2())
        if sl.area_override_m2 > 0:
            eff_w = math.sqrt(area_each)
            eff_l = eff_w
        else:
            eff_w, eff_l = max(0.0, sl.width_m), max(0.0, sl.length_m)
        layers = max(1, int(sl.rebar_layers))
        if sl.rebar_x_size and sl.rebar_x_spacing_m > 0 and eff_w > 0 and eff_l > 0:
            dia_x, _ = _spec_meta(sl.rebar_x_size)
            bars_x = math.floor(eff_l / sl.rebar_x_spacing_m) + 1
            cut_x = eff_w + 2.0 * s.hook_d * dia_x
            _push(sl.rebar_x_size, sl.code, f"พื้น {sl.code}", "เหล็กพื้นแกน X", cut_x, bars_x * layers, n)
        if sl.rebar_y_size and sl.rebar_y_spacing_m > 0 and eff_w > 0 and eff_l > 0:
            dia_y, _ = _spec_meta(sl.rebar_y_size)
            bars_y = math.floor(eff_w / sl.rebar_y_spacing_m) + 1
            cut_y = eff_l + 2.0 * s.hook_d * dia_y
            _push(sl.rebar_y_size, sl.code, f"พื้น {sl.code}", "เหล็กพื้นแกน Y", cut_y, bars_y * layers, n)

    # 5. RC Stairs
    for st in project.stairs:
        n = max(0, int(st.count))
        w = max(0.0, st.stair_width_m)
        slope_len = math.hypot(max(0.0, st.flight_run_m), max(0.0, st.flight_rise_m))
        land_len = (max(0.0, st.landing_area_m2) / w) if w > 0 else 0.0
        layers = 2 if st.double_layer else 1
        if st.main_bar_size and st.main_bar_spacing_m > 0 and w > 0:
            dia_m, _ = _spec_meta(st.main_bar_size)
            bars_m = math.floor(w / st.main_bar_spacing_m) + 1
            cut_m = slope_len + land_len + 2.0 * s.hook_d * dia_m
            _push(st.main_bar_size, st.code, f"บันได {st.code}", "เหล็กหลักแนวเอียง", cut_m, bars_m * layers, n)
        if st.dist_bar_size and st.dist_bar_spacing_m > 0 and (slope_len + land_len) > 0:
            dia_d, _ = _spec_meta(st.dist_bar_size)
            bars_d = math.floor((slope_len + land_len) / st.dist_bar_spacing_m) + 1
            cut_d = w + 2.0 * s.hook_d * dia_d
            _push(st.dist_bar_size, st.code, f"บันได {st.code}", "เหล็กกันร้าวขวาง", cut_d, bars_d * layers, n)

    return demands


def optimize_rebar_size_cutting(
    bar_size: str,
    demands: List[CutDemand],
    settings: ProjectSettings,
) -> RebarSizeCuttingSummary:
    """Run Best-Fit Decreasing 1D cutting optimization for one rebar diameter (no illegal splicing)."""
    spec = settings.get_rebar(bar_size)
    grade = spec.grade if spec else "SD40"
    wpm = spec.weight_per_m if spec else 0.888
    stock_len = spec.standard_length_m if spec else 10.0

    # Expand into individual pieces sorted descending by length (longest cuts first)
    pieces: List[Tuple[float, str, str, str]] = []
    for d in demands:
        for _ in range(d.total_qty):
            pieces.append((d.cut_length_m, d.element_code, d.element_label, d.role_name))
    pieces.sort(key=lambda x: (-x[0], x[1], x[3]))

    # Active stock bars: track remaining capacity + list of PlacedCut
    bars: List[StockBarPlan] = []
    # Maintain remaining lengths list for fast Best-Fit lookup
    remaining_caps: List[float] = []

    reuse_agg: Dict[Tuple[str, float, str, float, float], int] = {}
    reused_pieces_cnt = 0
    reused_len_m = 0.0

    for plen, code, elem_label, role_name in pieces:
        # Find the existing bar with the SMALLEST remaining space >= plen (Best-Fit)
        best_idx = -1
        best_rem = float("inf")
        for idx, rem in enumerate(remaining_caps):
            if rem + 1e-6 >= plen and rem < best_rem:
                best_rem = rem
                best_idx = idx
                if abs(rem - plen) < 1e-4:
                    break

        if best_idx >= 0:
            bar = bars[best_idx]
            rem_before = remaining_caps[best_idx]
            primary_cut = bar.cuts[0]
            # Mark as offcut reuse if placed on a bar started by a different element or different cut length
            is_offcut_reuse = (
                primary_cut.element_code != code
                or primary_cut.role_name != role_name
                or abs(primary_cut.length_m - plen) > 0.05
            )
            src_label = f"{primary_cut.element_label} ({primary_cut.role_name})"
            rem_after = max(0.0, rem_before - plen)
            bar.cuts.append(
                PlacedCut(
                    element_code=code,
                    element_label=elem_label,
                    role_name=role_name,
                    length_m=plen,
                    reused_from_offcut=is_offcut_reuse,
                    offcut_source_label=(
                        f"♻ ใช้เศษจาก {src_label} (เหลือ {rem_before:.2f} ม.)"
                        if is_offcut_reuse
                        else ""
                    ),
                )
            )
            remaining_caps[best_idx] = rem_after
            if is_offcut_reuse:
                reused_pieces_cnt += 1
                reused_len_m += plen
                rkey = (
                    src_label,
                    round(rem_before, 2),
                    f"{elem_label} ({role_name})",
                    round(plen, 3),
                    round(rem_after, 2),
                )
                reuse_agg[rkey] = reuse_agg.get(rkey, 0) + 1
        else:
            new_bar = StockBarPlan(
                bar_index=len(bars) + 1,
                bar_size=bar_size,
                stock_length_m=stock_len,
                cuts=[
                    PlacedCut(
                        element_code=code,
                        element_label=elem_label,
                        role_name=role_name,
                        length_m=plen,
                        reused_from_offcut=False,
                    )
                ],
            )
            bars.append(new_bar)
            remaining_caps.append(max(0.0, stock_len - plen))

    # Finalize bar leftovers & classification
    usable_cnt = 0
    usable_len = 0.0
    scrap_len = 0.0
    net_len = 0.0

    for bar, rem in zip(bars, remaining_caps):
        used = sum(c.length_m for c in bar.cuts)
        leftover = max(0.0, stock_len - used)
        bar.used_length_m = used
        bar.leftover_m = leftover
        status, tag = _suggest_offcut_tag(bar_size, leftover)
        bar.leftover_status = status
        bar.leftover_tag = tag
        net_len += used
        if status == "usable_offcut":
            usable_cnt += 1
            usable_len += leftover
        elif status == "scrap":
            scrap_len += leftover

    full_bars_cnt = len(bars)
    full_len = full_bars_cnt * stock_len
    full_kg = full_len * wpm
    net_kg = net_len * wpm
    leftover_len = max(0.0, full_len - net_len)
    leftover_kg = leftover_len * wpm
    waste_pct = (leftover_len / net_len * 100.0) if net_len > 0 else 0.0

    # Group identical cutting patterns for crisp UI & Excel display
    pat_map: Dict[Tuple, List[StockBarPlan]] = {}
    for bar in bars:
        sig = bar.pattern_signature()
        pat_map.setdefault(sig, []).append(bar)

    patterns: List[CuttingPatternGroup] = []
    for idx, (_, group_bars) in enumerate(
        sorted(pat_map.items(), key=lambda kv: (-len(kv[1]), -kv[1][0].used_length_m)),
        start=1,
    ):
        rep = len(group_bars)
        sample = group_bars[0]
        tot_lo_m = sample.leftover_m * rep
        patterns.append(
            CuttingPatternGroup(
                pattern_no=idx,
                bar_size=bar_size,
                stock_length_m=stock_len,
                repeat_count=rep,
                sample_bar=sample,
                total_leftover_m=tot_lo_m,
                total_leftover_kg=tot_lo_m * wpm,
            )
        )

    reuse_records = [
        OffcutReuseRecord(
            bar_size=bar_size,
            source_label=src,
            offcut_before_m=rem_b,
            target_label=tgt,
            used_length_m=ulen,
            remaining_after_m=rem_a,
            repeat_count=cnt,
        )
        for (src, rem_b, tgt, ulen, rem_a), cnt in sorted(
            reuse_agg.items(), key=lambda kv: (-kv[1], -kv[0][3])
        )
    ]

    return RebarSizeCuttingSummary(
        bar_size=bar_size,
        grade=grade,
        weight_per_m=wpm,
        stock_length_m=stock_len,
        total_cut_pieces=len(pieces),
        net_length_m=net_len,
        net_weight_kg=net_kg,
        full_bars_count=full_bars_cnt,
        full_bars_length_m=full_len,
        full_bars_weight_kg=full_kg,
        leftover_length_m=leftover_len,
        leftover_weight_kg=leftover_kg,
        actual_waste_pct=waste_pct,
        usable_offcut_count=usable_cnt,
        usable_offcut_length_m=usable_len,
        usable_offcut_weight_kg=usable_len * wpm,
        scrap_length_m=scrap_len,
        scrap_weight_kg=scrap_len * wpm,
        reused_offcut_pieces=reused_pieces_cnt,
        reused_offcut_length_m=reused_len_m,
        reused_offcut_weight_kg=reused_len_m * wpm,
        patterns=patterns,
        reuse_records=reuse_records,
        bars=bars,
    )


def optimize_project_rebar_cutting(project: Project) -> ProjectCuttingReport:
    """Run 10m cutting stock optimization across all rebar diameters in a project."""
    demands = extract_project_cut_demands(project)
    by_size_demands: Dict[str, List[CutDemand]] = {}
    for d in demands:
        by_size_demands.setdefault(d.bar_size, []).append(d)

    def _sort_key(size: str) -> float:
        sp = project.settings.get_rebar(size)
        return sp.diameter_mm if sp else 999.0

    report = ProjectCuttingReport()
    for size in sorted(by_size_demands.keys(), key=_sort_key):
        res = optimize_rebar_size_cutting(size, by_size_demands[size], project.settings)
        report.by_size[size] = res
        report.total_full_bars += res.full_bars_count
        report.total_full_bars_length_m += res.full_bars_length_m
        report.total_full_bars_weight_kg += res.full_bars_weight_kg
        report.total_net_length_m += res.net_length_m
        report.total_net_weight_kg += res.net_weight_kg
        report.total_leftover_length_m += res.leftover_length_m
        report.total_leftover_weight_kg += res.leftover_weight_kg
        report.total_usable_offcut_length_m += res.usable_offcut_length_m
        report.total_usable_offcut_weight_kg += res.usable_offcut_weight_kg
        report.total_scrap_length_m += res.scrap_length_m
        report.total_scrap_weight_kg += res.scrap_weight_kg
        report.total_reused_pieces += res.reused_offcut_pieces
        report.total_reused_length_m += res.reused_offcut_length_m
        report.total_reused_weight_kg += res.reused_offcut_weight_kg

    return report
