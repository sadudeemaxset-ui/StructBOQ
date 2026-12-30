"""3D Rebar Geometry & Step-by-Step Calculation Breakdown Engine.

Generates exact 3D bar polylines (in meters) and transparent Thai formula breakdowns
for Footings, Columns/Pedestals, RC Beams, RC Slabs (Cast-in-place / Precast), and RC Stairs.
Every calculated length and weight matches the core takeoff engines exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import List, Tuple, Union

from ..core.models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    ProjectSettings,
    SlabItem,
    StairItem,
)

Point3D = Tuple[float, float, float]


@dataclass
class ConcreteBox3D:
    """Axis-aligned concrete volume or wedge for translucent 3D rendering."""

    x0: float
    y0: float
    z0: float
    x1: float
    y1: float
    z1: float
    label: str = "คอนกรีต"


@dataclass
class RebarGroup3D:
    """One logical group of reinforcing bars (e.g., Top Main Bars, Stirrups, X-Mat)."""

    group_id: str
    name: str  # e.g. "เหล็กตะแกรงแกน X (ล่าง)"
    bar_size: str  # e.g. "DB16"
    color_hex: str  # e.g. "#dc2626"
    bar_count_per_unit: int  # bars per 1 element unit
    unit_count: int  # number of elements (e.g. 8 footings)
    cut_length_m: float  # length of 1 cut bar (m)
    total_length_m: float  # total net length across all units (m)
    weight_per_m: float  # kg/m
    net_weight_kg: float  # kg (net)
    waste_pct: float  # %
    gross_weight_kg: float  # kg (including waste)
    formula_steps: List[str] = field(default_factory=list)
    polylines: List[List[Point3D]] = field(default_factory=list)


@dataclass
class Rebar3DModel:
    """Complete 3D structural element model with concrete shell, rebar groups, and calculation summary."""

    element_type: str  # footing | column | beam | slab | stair
    code: str
    title: str
    subtitle: str
    concrete_boxes: List[ConcreteBox3D] = field(default_factory=list)
    concrete_polylines: List[List[Point3D]] = field(default_factory=list)  # custom shapes (stair)
    rebar_groups: List[RebarGroup3D] = field(default_factory=list)
    general_notes: List[str] = field(default_factory=list)

    @property
    def total_net_weight_kg(self) -> float:
        return sum(g.net_weight_kg for g in self.rebar_groups)

    @property
    def total_gross_weight_kg(self) -> float:
        return sum(g.gross_weight_kg for g in self.rebar_groups)

    def bounds(self) -> Tuple[Point3D, Point3D]:
        xs, ys, zs = [], [], []
        for b in self.concrete_boxes:
            xs.extend([b.x0, b.x1])
            ys.extend([b.y0, b.y1])
            zs.extend([b.z0, b.z1])
        for g in self.rebar_groups:
            for pl in g.polylines:
                for x, y, z in pl:
                    xs.append(x)
                    ys.append(y)
                    zs.append(z)
        if not xs:
            return ((-1.0, -1.0, -1.0), (1.0, 1.0, 1.0))
        return ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))


def _rebar_info(settings: ProjectSettings, size: str) -> Tuple[float, float, float, float]:
    """Return (dia_m, weight_per_m, waste_pct, std_len_m)."""
    spec = settings.get_rebar(size)
    if spec:
        return (
            spec.diameter_mm / 1000.0,
            spec.weight_per_m,
            spec.waste_pct,
            spec.standard_length_m,
        )
    return (0.012, 0.888, 7.0, 10.0)


def _linspace(start: float, end: float, count: int) -> List[float]:
    if count <= 1:
        return [(start + end) * 0.5]
    step = (end - start) / (count - 1)
    return [start + i * step for i in range(count)]


# =============================================================================
# 1. Footing 3D Model
# =============================================================================
def build_footing_3d(item: FootingItem, settings: ProjectSettings) -> Rebar3DModel:
    n = max(1, int(item.count))
    w = max(0.2, float(item.width_m))
    l = max(0.2, float(item.length_m))
    t = max(0.15, float(item.thickness_m))
    cover = max(0.02, float(item.concrete_cover_m))
    layers = max(1, int(item.rebar_layers))
    hook_v = max(0.10, t - 2.0 * cover)

    conc_1 = w * l * t
    fw_1 = 2.0 * (w + l) * t
    model = Rebar3DModel(
        element_type="footing",
        code=item.code,
        title=f"ฐานราก {item.code} — {item.description}",
        subtitle=f"ขนาด {w:.2f} × {l:.2f} × {t:.2f} ม. | จำนวน {n} ฐาน | ระยะหุ้ม {cover*100:.1f} ซม.",
        concrete_boxes=[ConcreteBox3D(0.0, 0.0, 0.0, w, l, t, f"คอนกรีตฐานราก {item.code}")],
        general_notes=[
            f"คอนกรีต (1 ฐาน) = {w:.2f} × {l:.2f} × {t:.2f} = {conc_1:.3f} ลบ.ม.  →  รวม {n} ฐาน = {conc_1:.3f} × {n} = {conc_1*n:.3f} ลบ.ม.",
            f"ไม้แบบ (1 ฐาน) = 2 × ({w:.2f} + {l:.2f}) × {t:.2f} = {fw_1:.2f} ตร.ม.  →  รวม {n} ฐาน = {fw_1:.2f} × {n} = {fw_1*n:.2f} ตร.ม.",
        ],
    )

    # X-direction mat (bars run along X=width, spaced along Y=length)
    if item.rebar_x_size and item.rebar_x_spacing_m > 0:
        dia_x, wpm_x, waste_x, _ = _rebar_info(settings, item.rebar_x_size)
        eff_y = max(0.0, l - 2.0 * cover)
        bars_x_per_layer = math.floor(eff_y / item.rebar_x_spacing_m) + 1
        cut_x = max(0.0, w - 2.0 * cover) + 2.0 * hook_v
        len_1_x = bars_x_per_layer * cut_x * layers
        kg_1_x = len_1_x * wpm_x
        tot_len_x = len_1_x * n
        net_kg_x = tot_len_x * wpm_x
        gross_kg_x = net_kg_x * (1.0 + waste_x / 100.0)

        polylines_x: List[List[Point3D]] = []
        ys = _linspace(cover, l - cover, bars_x_per_layer)
        z_levels = [cover] if layers == 1 else [cover, t - cover]
        for z_idx, z in enumerate(z_levels):
            z_hook_end = min(t - cover, z + hook_v) if z_idx == 0 else max(cover, z - hook_v)
            for y in ys:
                polylines_x.append([
                    (cover, y, z_hook_end),
                    (cover, y, z),
                    (w - cover, y, z),
                    (w - cover, y, z_hook_end),
                ])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="footing_x",
                name=f"เหล็กตะแกรงแกน X ({item.rebar_x_size}@{item.rebar_x_spacing_m:.2f}, {layers} ชั้น)",
                bar_size=item.rebar_x_size,
                color_hex="#dc2626",
                bar_count_per_unit=bars_x_per_layer * layers,
                unit_count=n,
                cut_length_m=cut_x,
                total_length_m=tot_len_x,
                weight_per_m=wpm_x,
                net_weight_kg=net_kg_x,
                waste_pct=waste_x,
                gross_weight_kg=gross_kg_x,
                formula_steps=[
                    f"1) ความยาวตัด 1 เส้น = ({w:.2f} - 2×{cover:.3f}) + งอขอ 2 ข้าง (2×{hook_v:.3f}) = {cut_x:.3f} ม./เส้น",
                    f"2) คิดที่ 1 ฐาน = {bars_x_per_layer * layers} เส้น × {cut_x:.3f} ม. = {len_1_x:.2f} ม./ฐาน ({kg_1_x:.2f} กก./ฐาน)",
                    f"3) คูณจำนวน {n} ฐาน = {len_1_x:.2f} × {n} = {tot_len_x:.2f} ม. ({bars_x_per_layer * layers * n} ท่อนตัด)",
                    f"4) น้ำหนักสุทธิรวม {n} ฐาน = {kg_1_x:.2f} × {n} = {net_kg_x:.2f} กก. (จัดตัดเหล็กเต็ม 10 ม. ในแท็บแผนตัดเหล็ก)",
                ],
                polylines=polylines_x,
            )
        )

    # Y-direction mat (bars run along Y=length, spaced along X=width)
    if item.rebar_y_size and item.rebar_y_spacing_m > 0:
        dia_y, wpm_y, waste_y, _ = _rebar_info(settings, item.rebar_y_size)
        eff_x = max(0.0, w - 2.0 * cover)
        bars_y_per_layer = math.floor(eff_x / item.rebar_y_spacing_m) + 1
        cut_y = max(0.0, l - 2.0 * cover) + 2.0 * hook_v
        len_1_y = bars_y_per_layer * cut_y * layers
        kg_1_y = len_1_y * wpm_y
        tot_len_y = len_1_y * n
        net_kg_y = tot_len_y * wpm_y
        gross_kg_y = net_kg_y * (1.0 + waste_y / 100.0)

        polylines_y: List[List[Point3D]] = []
        xs = _linspace(cover, w - cover, bars_y_per_layer)
        z_levels = [cover + 0.018] if layers == 1 else [cover + 0.018, t - cover - 0.018]
        for z_idx, z in enumerate(z_levels):
            z_hook_end = min(t - cover, z + hook_v * 0.92) if z_idx == 0 else max(cover, z - hook_v * 0.92)
            for x in xs:
                polylines_y.append([
                    (x, cover, z_hook_end),
                    (x, cover, z),
                    (x, l - cover, z),
                    (x, l - cover, z_hook_end),
                ])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="footing_y",
                name=f"เหล็กตะแกรงแกน Y ({item.rebar_y_size}@{item.rebar_y_spacing_m:.2f}, {layers} ชั้น)",
                bar_size=item.rebar_y_size,
                color_hex="#2563eb",
                bar_count_per_unit=bars_y_per_layer * layers,
                unit_count=n,
                cut_length_m=cut_y,
                total_length_m=tot_len_y,
                weight_per_m=wpm_y,
                net_weight_kg=net_kg_y,
                waste_pct=waste_y,
                gross_weight_kg=gross_kg_y,
                formula_steps=[
                    f"1) ความยาวตัด 1 เส้น = ({l:.2f} - 2×{cover:.3f}) + งอขอ 2 ข้าง (2×{hook_v:.3f}) = {cut_y:.3f} ม./เส้น",
                    f"2) คิดที่ 1 ฐาน = {bars_y_per_layer * layers} เส้น × {cut_y:.3f} ม. = {len_1_y:.2f} ม./ฐาน ({kg_1_y:.2f} กก./ฐาน)",
                    f"3) คูณจำนวน {n} ฐาน = {len_1_y:.2f} × {n} = {tot_len_y:.2f} ม. ({bars_y_per_layer * layers * n} ท่อนตัด)",
                    f"4) น้ำหนักสุทธิรวม {n} ฐาน = {kg_1_y:.2f} × {n} = {net_kg_y:.2f} กก. (จัดตัดเหล็กเต็ม 10 ม. ในแท็บแผนตัดเหล็ก)",
                ],
                polylines=polylines_y,
            )
        )

    return model


# =============================================================================
# 2. Column / Pedestal 3D Model
# =============================================================================
def _column_bar_positions(w: float, d: float, cover: float, total_bars: int) -> List[Tuple[float, float]]:
    """Place vertical bars symmetrically around the column core perimeter."""
    x0, x1 = cover, max(cover + 0.02, w - cover)
    y0, y1 = cover, max(cover + 0.02, d - cover)
    pts: List[Tuple[float, float]] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if total_bars <= 4:
        return pts[: max(1, total_bars)]
    rem = total_bars - 4
    # Distribute remaining bars along the 4 edges
    per_edge = [rem // 4] * 4
    for i in range(rem % 4):
        per_edge[i] += 1
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    for (p1, p2), k in zip(edges, per_edge):
        for j in range(1, k + 1):
            t = j / (k + 1)
            pts.append((p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t))
    return pts


def build_column_3d(item: ColumnItem, settings: ProjectSettings) -> Rebar3DModel:
    n = max(1, int(item.count))
    w = max(0.15, float(item.width_m))
    d = max(0.15, float(item.depth_m))
    h = max(0.30, float(item.height_m))
    cover = max(0.02, float(item.concrete_cover_m))

    conc_1 = w * d * h
    fw_1 = 2.0 * (w + d) * h
    model = Rebar3DModel(
        element_type="column",
        code=item.code,
        title=f"เสา {item.code} ({item.floor_level}) — {item.description}",
        subtitle=f"หน้าตัด {w:.2f} × {d:.2f} ม. สูง {h:.2f} ม. | จำนวน {n} ต้น",
        concrete_boxes=[ConcreteBox3D(0.0, 0.0, 0.0, w, d, h, f"คอนกรีตเสา {item.code}")],
        general_notes=[
            f"คอนกรีต (1 ต้น) = {w:.2f} × {d:.2f} × {h:.2f} = {conc_1:.3f} ลบ.ม.  →  รวม {n} ต้น = {conc_1:.3f} × {n} = {conc_1*n:.3f} ลบ.ม.",
            f"ไม้แบบ (1 ต้น) = 2 × ({w:.2f} + {d:.2f}) × {h:.2f} = {fw_1:.2f} ตร.ม.  →  รวม {n} ต้น = {fw_1:.2f} × {n} = {fw_1*n:.2f} ตร.ม.",
        ],
    )

    total_main_cnt = max(0, item.main_bar_count) + max(0, item.main_bar2_count if item.main_bar2_size else 0)
    all_xy = _column_bar_positions(w, d, cover, max(4, total_main_cnt))
    cx, cy = w * 0.5, d * 0.5

    def _add_main_group(gid: str, label: str, bar_size: str, count: int, xy_slice: List[Tuple[float, float]], color: str) -> None:
        if not bar_size or count <= 0:
            return
        dia, wpm, waste, _ = _rebar_info(settings, bar_size)
        lap = (settings.lap_splice_d * dia) if item.include_lap_splice else 0.0
        dowel = max(0.0, item.dowel_hook_m) if item.include_footing_dowel else 0.0
        bar_len = h + lap + dowel
        len_1 = bar_len * count
        kg_1 = len_1 * wpm
        tot_len = len_1 * n
        net_kg = tot_len * wpm
        gross_kg = net_kg * (1.0 + waste / 100.0)

        polylines: List[List[Point3D]] = []
        for x, y in xy_slice[:count]:
            pts: List[Point3D] = []
            if dowel > 0:
                dx = 1.0 if x >= cx else -1.0
                dy = 1.0 if y >= cy else -1.0
                norm = math.hypot(dx, dy) or 1.0
                pts.append((x + (dx / norm) * dowel, y + (dy / norm) * dowel, 0.0))
            pts.append((x, y, 0.0))
            pts.append((x, y, h + lap))
            polylines.append(pts)

        steps = [
            f"1) ความยาวตัด 1 เส้น = สูง {h:.2f} + ทาบ {lap:.3f} + งอขอ {dowel:.2f} = {bar_len:.3f} ม./เส้น",
            f"2) คิดที่ 1 ต้น = {count} เส้น × {bar_len:.3f} ม. = {len_1:.2f} ม./ต้น ({kg_1:.2f} กก./ต้น)",
            f"3) คูณจำนวน {n} ต้น = {len_1:.2f} × {n} = {tot_len:.2f} ม. ({count * n} ท่อนตัด)",
            f"4) น้ำหนักสุทธิรวม {n} ต้น = {kg_1:.2f} × {n} = {net_kg:.2f} กก. (จัดตัดเหล็กเต็ม 10 ม. ในแท็บแผนตัดเหล็ก)",
        ]
        model.rebar_groups.append(
            RebarGroup3D(
                group_id=gid,
                name=f"{label} ({count}-{bar_size})",
                bar_size=bar_size,
                color_hex=color,
                bar_count_per_unit=count,
                unit_count=n,
                cut_length_m=bar_len,
                total_length_m=tot_len,
                weight_per_m=wpm,
                net_weight_kg=net_kg,
                waste_pct=waste,
                gross_weight_kg=gross_kg,
                formula_steps=steps,
                polylines=polylines,
            )
        )

    _add_main_group("col_main1", "เหล็กยืนหลัก", item.main_bar_size, item.main_bar_count, all_xy[: item.main_bar_count], "#dc2626")
    if item.main_bar2_size and item.main_bar2_count > 0:
        _add_main_group(
            "col_main2",
            "เหล็กยืนเสริมชุด 2",
            item.main_bar2_size,
            item.main_bar2_count,
            all_xy[item.main_bar_count : item.main_bar_count + item.main_bar2_count],
            "#f59e0b",
        )

    # Stirrups
    if item.stirrup_size and item.stirrup_spacing_m > 0:
        _, wpm_s, waste_s, _ = _rebar_info(settings, item.stirrup_size)
        num_st = math.floor(h / item.stirrup_spacing_m) + 1
        core_w = max(0.05, w - 2.0 * cover)
        core_d = max(0.05, d - 2.0 * cover)
        outer_len = 2.0 * (core_w + core_d) + settings.stirrup_hook_m
        inner_len = (max(core_w, core_d) + settings.stirrup_hook_m) if item.has_inner_tie else 0.0
        st_len = outer_len + inner_len
        len_1_s = num_st * st_len
        kg_1_s = len_1_s * wpm_s
        tot_st_len = len_1_s * n
        net_kg_s = tot_st_len * wpm_s
        gross_kg_s = net_kg_s * (1.0 + waste_s / 100.0)

        vis_cnt = min(num_st, 26)
        zs = _linspace(0.05, max(0.06, h - 0.05), vis_cnt)
        sx0, sx1 = cover, max(cover + 0.03, w - cover)
        sy0, sy1 = cover, max(cover + 0.03, d - cover)
        polylines_s: List[List[Point3D]] = []
        for z in zs:
            polylines_s.append([
                (sx0 + 0.02, sy0 + 0.02, z),
                (sx0, sy0, z),
                (sx1, sy0, z),
                (sx1, sy1, z),
                (sx0, sy1, z),
                (sx0, sy0, z),
                (sx0 + 0.02, sy0 + 0.03, z),
            ])
            if item.has_inner_tie:
                polylines_s.append([(sx0, (sy0 + sy1) * 0.5, z), (sx1, (sy0 + sy1) * 0.5, z)])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="col_stirrup",
                name=f"เหล็กปลอก ({item.stirrup_size}@{item.stirrup_spacing_m:.2f})"
                + (" + ปลอกรัดกลาง" if item.has_inner_tie else ""),
                bar_size=item.stirrup_size,
                color_hex="#059669",
                bar_count_per_unit=num_st,
                unit_count=n,
                cut_length_m=st_len,
                total_length_m=tot_st_len,
                weight_per_m=wpm_s,
                net_weight_kg=net_kg_s,
                waste_pct=waste_s,
                gross_weight_kg=gross_kg_s,
                formula_steps=[
                    f"1) ความยาวตัด 1 ปลอก = 2 × ({core_w:.3f} + {core_d:.3f}) + ขอ {settings.stirrup_hook_m:.2f} = {st_len:.3f} ม./ปลอก",
                    f"2) คิดที่ 1 ต้น = {num_st} ปลอก × {st_len:.3f} ม. = {len_1_s:.2f} ม./ต้น ({kg_1_s:.2f} กก./ต้น)",
                    f"3) คูณจำนวน {n} ต้น = {len_1_s:.2f} × {n} = {tot_st_len:.2f} ม. ({num_st * n} ปลอก)",
                    f"4) น้ำหนักสุทธิรวม {n} ต้น = {kg_1_s:.2f} × {n} = {net_kg_s:.2f} กก.",
                ],
                polylines=polylines_s,
            )
        )

    return model


# =============================================================================
# 3. RC Beam 3D Model
# =============================================================================
def build_beam_3d(item: BeamItem, settings: ProjectSettings) -> Rebar3DModel:
    n = max(1, int(item.count))
    w = max(0.12, float(item.width_m))
    d = max(0.20, float(item.depth_m))
    length = max(0.50, float(item.length_m))
    cover = max(0.02, float(item.concrete_cover_m))

    # For very long aggregated beams (e.g. 64m), show a proportional 4.5m representative bay in 3D
    vis_l = min(length, 4.5)
    scale_note = (
        f"หมายเหตุภาพ 3 มิติ: แสดงช่วงคานตัวแทนยาว {vis_l:.1f} ม. จากความยาวรวมทั้งหมด {length*n:.2f} ม. (สูตรคำนวณคิดตามความยาวจริงเต็ม {length*n:.2f} ม.)"
        if length > 4.5
        else f"ความยาวคานจริง = {length:.2f} ม. × {n} ชุด = {length*n:.2f} ม."
    )

    bottom_fw = w if item.include_bottom_formwork else 0.0
    conc_1 = w * d * length
    fw_1 = (2.0 * d + bottom_fw) * length
    model = Rebar3DModel(
        element_type="beam",
        code=item.code,
        title=f"คาน {item.code} ({item.floor_level}) — {item.description}",
        subtitle=f"หน้าตัด {w:.2f} × {d:.2f} ม. | ยาวคานละ {length:.2f} ม. × {n} คาน (ยาวรวม {length*n:.2f} ม.)",
        concrete_boxes=[ConcreteBox3D(0.0, 0.0, 0.0, vis_l, w, d, f"คอนกรีตคาน {item.code}")],
        general_notes=[
            scale_note,
            f"คอนกรีต (1 คาน ยาว {length:.2f} ม.) = {w:.2f} × {d:.2f} × {length:.2f} = {conc_1:.3f} ลบ.ม.  →  รวม {n} คาน = {conc_1:.3f} × {n} = {conc_1*n:.3f} ลบ.ม.",
            f"ไม้แบบ (1 คาน) = (2×{d:.2f} + {bottom_fw:.2f}) × {length:.2f} = {fw_1:.2f} ตร.ม.  →  รวม {n} คาน = {fw_1:.2f} × {n} = {fw_1*n:.2f} ตร.ม.",
        ],
    )

    hook_z_top = max(cover, d - cover - 0.12)
    hook_z_bot = min(d - cover, cover + 0.12)

    def _add_cont(gid: str, label: str, bar_size: str, count: int, z_pos: float, hook_end_z: float, color: str) -> None:
        if not bar_size or count <= 0:
            return
        dia, wpm, waste, std_len = _rebar_info(settings, bar_size)
        num_laps = max(0, math.floor((length - 0.001) / std_len))
        lap_extra = num_laps * settings.lap_splice_d * dia
        end_hooks = 2.0 * settings.hook_d * dia
        bar_len = length + lap_extra + end_hooks
        len_1 = bar_len * count
        kg_1 = len_1 * wpm
        tot_len = len_1 * n
        net_kg = tot_len * wpm
        gross_kg = net_kg * (1.0 + waste / 100.0)

        ys = _linspace(cover + 0.01, max(cover + 0.02, w - cover - 0.01), count)
        polylines: List[List[Point3D]] = []
        for y in ys:
            polylines.append([
                (cover, y, hook_end_z),
                (cover, y, z_pos),
                (vis_l - cover, y, z_pos),
                (vis_l - cover, y, hook_end_z),
            ])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id=gid,
                name=f"{label} ({count}-{bar_size})",
                bar_size=bar_size,
                color_hex=color,
                bar_count_per_unit=count,
                unit_count=n,
                cut_length_m=bar_len,
                total_length_m=tot_len,
                weight_per_m=wpm,
                net_weight_kg=net_kg,
                waste_pct=waste,
                gross_weight_kg=gross_kg,
                formula_steps=[
                    f"1) ความยาวตัด 1 เส้น = คาน {length:.2f} + ทาบ {lap_extra:.3f} + งอขอ 2 ปลาย ({end_hooks:.3f}) = {bar_len:.3f} ม./เส้น",
                    f"2) คิดที่ 1 คาน = {count} เส้น × {bar_len:.3f} ม. = {len_1:.2f} ม./คาน ({kg_1:.2f} กก./คาน)",
                    f"3) คูณจำนวน {n} คาน = {len_1:.2f} × {n} = {tot_len:.2f} ม. ({count * n} ท่อนตัด ยาวท่อนละ {bar_len:.3f} ม.)",
                    f"4) น้ำหนักสุทธิรวม {n} คาน = {kg_1:.2f} × {n} = {net_kg:.2f} กก. (จัดตัดเหล็กเส้นเต็ม 10 ม. ในแท็บแผนตัดเหล็ก)",
                ],
                polylines=polylines,
            )
        )

    _add_cont("beam_top", "เหล็กบนตลอดแนว", item.top_bar_size, item.top_bar_count, d - cover, hook_z_top, "#dc2626")
    _add_cont("beam_bot", "เหล็กล่างตลอดแนว", item.bot_bar_size, item.bot_bar_count, cover, hook_z_bot, "#2563eb")

    if item.side_bar_size and item.side_bar_count > 0:
        _add_cont("beam_side", "เหล็กข้างคาน (กันบิด)", item.side_bar_size, item.side_bar_count, d * 0.5, d * 0.5, "#9333ea")

    # Extra top bars (at both ends = ratio/2 each end visually)
    if item.extra_top_size and item.extra_top_count > 0 and item.extra_top_ratio > 0:
        dia, wpm, waste, _ = _rebar_info(settings, item.extra_top_size)
        hook_ex = 2.0 * settings.hook_d * dia
        bar_len = length * item.extra_top_ratio + hook_ex
        len_1 = bar_len * item.extra_top_count
        kg_1 = len_1 * wpm
        tot_len = len_1 * n
        net_kg = tot_len * wpm
        gross_kg = net_kg * (1.0 + waste / 100.0)

        ys = _linspace(cover + 0.02, max(cover + 0.03, w - cover - 0.02), item.extra_top_count)
        z_ex = d - cover - 0.035
        seg = vis_l * min(0.45, item.extra_top_ratio * 0.5)
        polylines_et: List[List[Point3D]] = []
        for y in ys:
            polylines_et.append([(cover, y, z_ex - 0.08), (cover, y, z_ex), (cover + seg, y, z_ex)])
            polylines_et.append([(vis_l - cover - seg, y, z_ex), (vis_l - cover, y, z_ex), (vis_l - cover, y, z_ex - 0.08)])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="beam_etop",
                name=f"เหล็กเสริมพิเศษบนหัวเสา ({item.extra_top_count}-{item.extra_top_size})",
                bar_size=item.extra_top_size,
                color_hex="#f59e0b",
                bar_count_per_unit=item.extra_top_count,
                unit_count=n,
                cut_length_m=bar_len,
                total_length_m=tot_len,
                weight_per_m=wpm,
                net_weight_kg=net_kg,
                waste_pct=waste,
                gross_weight_kg=gross_kg,
                formula_steps=[
                    f"1) ความยาวตัด 1 เส้น = ({item.extra_top_ratio:.2f} × {length:.2f}) + งอขอ 2 ปลาย ({hook_ex:.3f}) = {bar_len:.3f} ม./เส้น",
                    f"2) คิดที่ 1 คาน = {item.extra_top_count} เส้น × {bar_len:.3f} ม. = {len_1:.2f} ม./คาน ({kg_1:.2f} กก./คาน)",
                    f"3) คูณจำนวน {n} คาน = {len_1:.2f} × {n} = {tot_len:.2f} ม. ({item.extra_top_count * n} ท่อนตัด)",
                    f"4) น้ำหนักสุทธิรวม {n} คาน = {kg_1:.2f} × {n} = {net_kg:.2f} กก.",
                ],
                polylines=polylines_et,
            )
        )

    # Extra bottom bars (mid-span)
    if item.extra_bot_size and item.extra_bot_count > 0 and item.extra_bot_ratio > 0:
        _, wpm, waste, _ = _rebar_info(settings, item.extra_bot_size)
        bar_len = length * item.extra_bot_ratio
        len_1 = bar_len * item.extra_bot_count
        kg_1 = len_1 * wpm
        tot_len = len_1 * n
        net_kg = tot_len * wpm
        gross_kg = net_kg * (1.0 + waste / 100.0)

        ys = _linspace(cover + 0.02, max(cover + 0.03, w - cover - 0.02), item.extra_bot_count)
        z_ex = cover + 0.035
        margin = vis_l * max(0.1, (1.0 - item.extra_bot_ratio) * 0.5)
        polylines_eb = [[(margin, y, z_ex), (vis_l - margin, y, z_ex)] for y in ys]

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="beam_ebot",
                name=f"เหล็กเสริมพิเศษล่างกลางคาน ({item.extra_bot_count}-{item.extra_bot_size})",
                bar_size=item.extra_bot_size,
                color_hex="#06b6d4",
                bar_count_per_unit=item.extra_bot_count,
                unit_count=n,
                cut_length_m=bar_len,
                total_length_m=tot_len,
                weight_per_m=wpm,
                net_weight_kg=net_kg,
                waste_pct=waste,
                gross_weight_kg=gross_kg,
                formula_steps=[
                    f"1) ความยาวตัด 1 เส้น = {item.extra_bot_ratio:.2f} × {length:.2f} = {bar_len:.3f} ม./เส้น",
                    f"2) คิดที่ 1 คาน = {item.extra_bot_count} เส้น × {bar_len:.3f} ม. = {len_1:.2f} ม./คาน ({kg_1:.2f} กก./คาน)",
                    f"3) คูณจำนวน {n} คาน = {len_1:.2f} × {n} = {tot_len:.2f} ม. → น้ำหนักสุทธิ {net_kg:.2f} กก.",
                ],
                polylines=polylines_eb,
            )
        )

    # Stirrups
    if item.stirrup_size and item.stirrup_spacing_m > 0:
        _, wpm_s, waste_s, _ = _rebar_info(settings, item.stirrup_size)
        num_st = math.floor(length / item.stirrup_spacing_m) + 1
        core_w = max(0.05, w - 2.0 * cover)
        core_d = max(0.05, d - 2.0 * cover)
        st_len = 2.0 * (core_w + core_d) + settings.stirrup_hook_m
        len_1_s = num_st * st_len
        kg_1_s = len_1_s * wpm_s
        tot_st_len = len_1_s * n
        net_kg_s = tot_st_len * wpm_s
        gross_kg_s = net_kg_s * (1.0 + waste_s / 100.0)

        vis_st = min(num_st, 22)
        xs = _linspace(0.08, max(0.10, vis_l - 0.08), vis_st)
        sy0, sy1 = cover, max(cover + 0.03, w - cover)
        sz0, sz1 = cover, max(cover + 0.03, d - cover)
        polylines_s = [
            [(x, sy0, sz0), (x, sy1, sz0), (x, sy1, sz1), (x, sy0, sz1), (x, sy0, sz0)]
            for x in xs
        ]

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="beam_stirrup",
                name=f"เหล็กปลอกคาน ({item.stirrup_size}@{item.stirrup_spacing_m:.2f})",
                bar_size=item.stirrup_size,
                color_hex="#059669",
                bar_count_per_unit=num_st,
                unit_count=n,
                cut_length_m=st_len,
                total_length_m=tot_st_len,
                weight_per_m=wpm_s,
                net_weight_kg=net_kg_s,
                waste_pct=waste_s,
                gross_weight_kg=gross_kg_s,
                formula_steps=[
                    f"1) ความยาวตัด 1 ปลอก = 2 × ({core_w:.3f} + {core_d:.3f}) + ขอ {settings.stirrup_hook_m:.2f} = {st_len:.3f} ม./ปลอก",
                    f"2) คิดที่ 1 คาน = {num_st} ปลอก × {st_len:.3f} ม. = {len_1_s:.2f} ม./คาน ({kg_1_s:.2f} กก./คาน)",
                    f"3) คูณจำนวน {n} คาน = {len_1_s:.2f} × {n} = {tot_st_len:.2f} ม. ({num_st * n} ปลอก)",
                    f"4) น้ำหนักสุทธิรวม {n} คาน = {kg_1_s:.2f} × {n} = {net_kg_s:.2f} กก.",
                ],
                polylines=polylines_s,
            )
        )

    return model


# =============================================================================
# 4. RC Slab 3D Model
# =============================================================================
def build_slab_3d(item: SlabItem, settings: ProjectSettings) -> Rebar3DModel:
    n = max(1, int(item.count))
    area_each = max(0.5, item.effective_area_m2())
    if item.area_override_m2 > 0:
        eff_w = math.sqrt(area_each)
        eff_l = eff_w
    else:
        eff_w = max(0.5, float(item.width_m))
        eff_l = max(0.5, float(item.length_m))

    vis_w, vis_l = min(eff_w, 4.0), min(eff_l, 4.0)

    if item.slab_type == "precast_plank":
        t_plank = max(0.04, float(item.thickness_m))
        t_top = max(0.04, float(item.topping_thick_m))
        top_1 = area_each * t_top
        model = Rebar3DModel(
            element_type="slab",
            code=item.code,
            title=f"พื้นสำเร็จรูป {item.code} ({item.floor_level}) — {item.description}",
            subtitle=f"พื้นที่ {area_each:.2f} ตร.ม./แผง × {n} แผง = {area_each*n:.2f} ตร.ม. | แผ่นพื้น {t_plank*100:.0f} ซม. + Topping {t_top*100:.0f} ซม. + {item.wiremesh_type}",
            concrete_boxes=[
                ConcreteBox3D(0.0, 0.0, 0.0, vis_w, vis_l, t_plank, "แผ่นพื้นสำเร็จรูป"),
                ConcreteBox3D(0.0, 0.0, t_plank, vis_w, vis_l, t_plank + t_top, "คอนกรีต Topping"),
            ],
            general_notes=[
                f"▶ คิดที่ 1 แผง: พื้นที่แผ่นพื้น = {area_each:.2f} ตร.ม./แผง | คอนกรีต Topping = {area_each:.2f} × {t_top:.2f} = {top_1:.3f} ลบ.ม./แผง",
                f"▶ คูณจำนวน {n} แผง: แผ่นพื้นรวม = {area_each:.2f} × {n} = {area_each*n:.2f} ตร.ม. | คอนกรีต Topping รวม = {top_1:.3f} × {n} = {top_1*n:.3f} ลบ.ม.",
                f"ตะแกรงเหล็กไวร์เมช {item.wiremesh_type} = {area_each:.2f} ตร.ม./แผง × {n} แผง = {area_each*n:.2f} ตร.ม. (เผื่อซ้อนทาบ {settings.waste_pct.get('wiremesh', 10.0):.0f}%)",
            ],
        )
        # Draw wiremesh grid in topping layer
        z_wm = t_plank + t_top * 0.5
        wm_lines: List[List[Point3D]] = []
        for x in _linspace(0.1, vis_w - 0.1, 12):
            wm_lines.append([(x, 0.1, z_wm), (x, vis_l - 0.1, z_wm)])
        for y in _linspace(0.1, vis_l - 0.1, 12):
            wm_lines.append([(0.1, y, z_wm), (vis_w - 0.1, y, z_wm)])

        wm_kg_m2 = settings.wiremesh_specs.get(item.wiremesh_type, 0.99)
        kg_1 = area_each * wm_kg_m2
        net_kg = kg_1 * n
        waste_wm = settings.waste_pct.get("wiremesh", 10.0)
        model.rebar_groups.append(
            RebarGroup3D(
                group_id="slab_wiremesh",
                name=f"ตะแกรงเหล็กไวร์เมช {item.wiremesh_type}",
                bar_size=item.wiremesh_type,
                color_hex="#059669",
                bar_count_per_unit=1,
                unit_count=n,
                cut_length_m=area_each,
                total_length_m=area_each * n,
                weight_per_m=wm_kg_m2,
                net_weight_kg=net_kg,
                waste_pct=waste_wm,
                gross_weight_kg=net_kg * (1.0 + waste_wm / 100.0),
                formula_steps=[
                    f"1) คิดที่ 1 แผง = พื้นที่ {area_each:.2f} ตร.ม./แผง (น้ำหนักอ้างอิง {kg_1:.2f} กก./แผง)",
                    f"2) คูณจำนวน {n} แผง = {area_each:.2f} × {n} = {area_each*n:.2f} ตร.ม. ({net_kg:.2f} กก.)",
                    f"3) พื้นที่รวมเผื่อซ้อนทาบ {waste_wm:.0f}% = {area_each*n*(1+waste_wm/100):.2f} ตร.ม.",
                ],
                polylines=wm_lines,
            )
        )
        return model

    # Cast-in-place RC slab
    t = max(0.08, float(item.thickness_m))
    layers = max(1, int(item.rebar_layers))
    conc_1 = area_each * t
    model = Rebar3DModel(
        element_type="slab",
        code=item.code,
        title=f"พื้นหล่อในที่ {item.code} ({item.floor_level}) — {item.description}",
        subtitle=f"ขนาด {eff_w:.2f} × {eff_l:.2f} × {t:.2f} ม. | {n} แผง (คิดทีละ 1 แผง → × {n}) | เหล็ก {layers} ชั้น",
        concrete_boxes=[ConcreteBox3D(0.0, 0.0, 0.0, vis_w, vis_l, t, f"คอนกรีตพื้น {item.code}")],
        general_notes=[
            f"▶ คิดที่ 1 แผง: พื้นที่ = {area_each:.2f} ตร.ม./แผง | คอนกรีต = {area_each:.2f} × {t:.2f} = {conc_1:.3f} ลบ.ม./แผง",
            f"▶ คูณจำนวน {n} แผง: พื้นที่รวม = {area_each:.2f} × {n} = {area_each*n:.2f} ตร.ม. | คอนกรีตรวม = {conc_1:.3f} × {n} = {conc_1*n:.3f} ลบ.ม.",
            "การตัดเหล็กจริงคิดจากเส้นเต็ม 10 ม. (ดูรายละเอียดแผนตัดเหล็ก 10 ม. & เศษเหล็ก)",
        ],
    )

    z_levels = [0.025] if layers == 1 else [0.025, max(0.04, t - 0.025)]

    if item.rebar_x_size and item.rebar_x_spacing_m > 0:
        dia_x, wpm_x, waste_x, _ = _rebar_info(settings, item.rebar_x_size)
        bars_x = math.floor(eff_l / item.rebar_x_spacing_m) + 1
        cut_x = eff_w + 2.0 * settings.hook_d * dia_x
        len_1_x = bars_x * layers * cut_x
        kg_1_x = len_1_x * wpm_x
        tot_len_x = len_1_x * n
        net_kg_x = kg_1_x * n
        gross_kg_x = net_kg_x * (1.0 + waste_x / 100.0)

        vis_bars = min(bars_x, 14)
        polylines_x: List[List[Point3D]] = []
        for z in z_levels:
            for y in _linspace(0.05, vis_l - 0.05, vis_bars):
                polylines_x.append([(0.05, y, z), (vis_w - 0.05, y, z)])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="slab_x",
                name=f"เหล็กพื้นแกน X ({item.rebar_x_size}@{item.rebar_x_spacing_m:.2f}, {layers} ชั้น)",
                bar_size=item.rebar_x_size,
                color_hex="#dc2626",
                bar_count_per_unit=bars_x * layers,
                unit_count=n,
                cut_length_m=cut_x,
                total_length_m=tot_len_x,
                weight_per_m=wpm_x,
                net_weight_kg=net_kg_x,
                waste_pct=waste_x,
                gross_weight_kg=gross_kg_x,
                formula_steps=[
                    f"1) ความยาวตัดต่อเส้น = {eff_w:.2f} + 2×({settings.hook_d:.0f}d) = {cut_x:.3f} ม./เส้น",
                    f"2) คิดที่ 1 แผง = (floor({eff_l:.2f}/{item.rebar_x_spacing_m:.2f})+1 = {bars_x} เส้น/ชั้น) × {layers} ชั้น × {cut_x:.3f} ม. = {len_1_x:.2f} ม./แผง ({kg_1_x:.2f} กก./แผง)",
                    f"3) คูณจำนวน {n} แผง = {len_1_x:.2f} × {n} = {tot_len_x:.2f} ม. ({bars_x * layers * n} เส้น)",
                    f"4) น้ำหนักสุทธิรวม {n} แผง = {kg_1_x:.2f} × {n} = {net_kg_x:.2f} กก.",
                ],
                polylines=polylines_x,
            )
        )

    if item.rebar_y_size and item.rebar_y_spacing_m > 0:
        dia_y, wpm_y, waste_y, _ = _rebar_info(settings, item.rebar_y_size)
        bars_y = math.floor(eff_w / item.rebar_y_spacing_m) + 1
        cut_y = eff_l + 2.0 * settings.hook_d * dia_y
        len_1_y = bars_y * layers * cut_y
        kg_1_y = len_1_y * wpm_y
        tot_len_y = len_1_y * n
        net_kg_y = kg_1_y * n
        gross_kg_y = net_kg_y * (1.0 + waste_y / 100.0)

        vis_bars = min(bars_y, 14)
        polylines_y: List[List[Point3D]] = []
        for z in z_levels:
            for x in _linspace(0.05, vis_w - 0.05, vis_bars):
                polylines_y.append([(x, 0.05, z + 0.01), (x, vis_l - 0.05, z + 0.01)])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="slab_y",
                name=f"เหล็กพื้นแกน Y ({item.rebar_y_size}@{item.rebar_y_spacing_m:.2f}, {layers} ชั้น)",
                bar_size=item.rebar_y_size,
                color_hex="#2563eb",
                bar_count_per_unit=bars_y * layers,
                unit_count=n,
                cut_length_m=cut_y,
                total_length_m=tot_len_y,
                weight_per_m=wpm_y,
                net_weight_kg=net_kg_y,
                waste_pct=waste_y,
                gross_weight_kg=gross_kg_y,
                formula_steps=[
                    f"1) ความยาวตัดต่อเส้น = {eff_l:.2f} + 2×({settings.hook_d:.0f}d) = {cut_y:.3f} ม./เส้น",
                    f"2) คิดที่ 1 แผง = (floor({eff_w:.2f}/{item.rebar_y_spacing_m:.2f})+1 = {bars_y} เส้น/ชั้น) × {layers} ชั้น × {cut_y:.3f} ม. = {len_1_y:.2f} ม./แผง ({kg_1_y:.2f} กก./แผง)",
                    f"3) คูณจำนวน {n} แผง = {len_1_y:.2f} × {n} = {tot_len_y:.2f} ม. ({bars_y * layers * n} เส้น)",
                    f"4) น้ำหนักสุทธิรวม {n} แผง = {kg_1_y:.2f} × {n} = {net_kg_y:.2f} กก.",
                ],
                polylines=polylines_y,
            )
        )

    return model


# =============================================================================
# 5. RC Stair 3D Model
# =============================================================================
def build_stair_3d(item: StairItem, settings: ProjectSettings) -> Rebar3DModel:
    n = max(1, int(item.count))
    w = max(0.6, float(item.stair_width_m))
    run = max(1.0, float(item.flight_run_m))
    rise = max(0.8, float(item.flight_rise_m))
    waist = max(0.10, float(item.waist_thick_m))
    risers = max(2, int(item.num_risers))
    land_area = max(0.0, float(item.landing_area_m2))
    land_t = max(0.10, float(item.landing_thick_m))
    land_len = (land_area / w) if w > 0 else 0.0
    slope_len = math.hypot(run, rise)
    layers = 2 if item.double_layer else 1

    # Stair concrete outline polylines (both stringer sides + landing)
    tread = run / risers
    riser_h = rise / risers
    conc_1 = (slope_len * waist * w) + (0.5 * tread * riser_h * risers * w) + (land_area * land_t)
    concrete_lines: List[List[Point3D]] = []
    for y in (0.0, w):
        profile: List[Point3D] = [(0.0, y, -waist)]
        for i in range(risers):
            profile.append((i * tread, y, i * riser_h))
            profile.append((i * tread, y, (i + 1) * riser_h))
            profile.append(((i + 1) * tread, y, (i + 1) * riser_h))
        if land_len > 0:
            profile.append((run + land_len, y, rise))
            profile.append((run + land_len, y, rise - land_t))
        profile.append((run, y, rise - waist))
        profile.append((0.0, y, -waist))
        concrete_lines.append(profile)

    model = Rebar3DModel(
        element_type="stair",
        code=item.code,
        title=f"บันได คสล. {item.code} — {item.description}",
        subtitle=f"กว้าง {w:.2f} ม. นอน {run:.2f} ม. สูง {rise:.2f} ม. ({risers} ขั้น) | {n} ชุด (คิดทีละ 1 ชุด → × {n})",
        concrete_boxes=[
            ConcreteBox3D(run, 0.0, rise - land_t, run + land_len, w, rise, "ชานพัก")
        ] if land_len > 0 else [],
        concrete_polylines=concrete_lines,
        general_notes=[
            f"▶ คิดที่ 1 ชุด: แนวเอียง = √({run:.2f}²+{rise:.2f}²) = {slope_len:.3f} ม. | ชานพักยาวเทียบเท่า = {land_len:.2f} ม. | คอนกรีต = {conc_1:.3f} ลบ.ม./ชุด",
            f"▶ คูณจำนวน {n} ชุด: คอนกรีตรวม = {conc_1:.3f} × {n} = {conc_1*n:.3f} ลบ.ม.",
            "การตัดเหล็กจริงคิดจากเส้นเต็ม 10 ม. (ดูรายละเอียดแผนตัดเหล็ก 10 ม. & เศษเหล็ก)",
        ],
    )

    z_offsets = [-waist * 0.7] if layers == 1 else [-waist * 0.75, -waist * 0.25]

    if item.main_bar_size and item.main_bar_spacing_m > 0:
        dia_m, wpm_m, waste_m, _ = _rebar_info(settings, item.main_bar_size)
        bars_m = math.floor(w / item.main_bar_spacing_m) + 1
        cut_m = slope_len + land_len + 2.0 * settings.hook_d * dia_m
        len_1_m = bars_m * layers * cut_m
        kg_1_m = len_1_m * wpm_m
        tot_len_m = len_1_m * n
        net_kg_m = kg_1_m * n
        gross_kg_m = net_kg_m * (1.0 + waste_m / 100.0)

        polylines_m: List[List[Point3D]] = []
        for dz in z_offsets:
            for y in _linspace(0.05, w - 0.05, min(bars_m, 12)):
                pts: List[Point3D] = [(0.0, y, dz), (run, y, rise + dz)]
                if land_len > 0:
                    pts.append((run + land_len - 0.05, y, rise + dz))
                polylines_m.append(pts)

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="stair_main",
                name=f"เหล็กหลักตามแนวเอียง ({item.main_bar_size}@{item.main_bar_spacing_m:.2f}, {layers} ชั้น)",
                bar_size=item.main_bar_size,
                color_hex="#dc2626",
                bar_count_per_unit=bars_m * layers,
                unit_count=n,
                cut_length_m=cut_m,
                total_length_m=tot_len_m,
                weight_per_m=wpm_m,
                net_weight_kg=net_kg_m,
                waste_pct=waste_m,
                gross_weight_kg=gross_kg_m,
                formula_steps=[
                    f"1) ความยาวตัดต่อเส้น = แนวเอียง {slope_len:.3f} + ชานพัก {land_len:.2f} + งอขอ 2 ปลาย ({2*settings.hook_d*dia_m:.3f}) = {cut_m:.3f} ม./เส้น",
                    f"2) คิดที่ 1 ชุด = (floor({w:.2f}/{item.main_bar_spacing_m:.2f})+1 = {bars_m} เส้น/ชั้น) × {layers} ชั้น × {cut_m:.3f} ม. = {len_1_m:.2f} ม./ชุด ({kg_1_m:.2f} กก./ชุด)",
                    f"3) คูณจำนวน {n} ชุด = {len_1_m:.2f} × {n} = {tot_len_m:.2f} ม. ({bars_m * layers * n} เส้น)",
                    f"4) น้ำหนักสุทธิรวม {n} ชุด = {kg_1_m:.2f} × {n} = {net_kg_m:.2f} กก.",
                ],
                polylines=polylines_m,
            )
        )

    if item.dist_bar_size and item.dist_bar_spacing_m > 0:
        dia_d, wpm_d, waste_d, _ = _rebar_info(settings, item.dist_bar_size)
        bars_d = math.floor((slope_len + land_len) / item.dist_bar_spacing_m) + 1
        cut_d = w + 2.0 * settings.hook_d * dia_d
        len_1_d = bars_d * layers * cut_d
        kg_1_d = len_1_d * wpm_d
        tot_len_d = len_1_d * n
        net_kg_d = kg_1_d * n
        gross_kg_d = net_kg_d * (1.0 + waste_d / 100.0)

        polylines_d: List[List[Point3D]] = []
        vis_d = min(bars_d, 16)
        for dz in z_offsets:
            for frac in _linspace(0.05, 0.95, vis_d):
                x = frac * (run + land_len)
                z = (min(x, run) / run) * rise + dz + 0.015
                polylines_d.append([(x, 0.05, z), (x, w - 0.05, z)])

        model.rebar_groups.append(
            RebarGroup3D(
                group_id="stair_dist",
                name=f"เหล็กกันร้าวตามขวาง ({item.dist_bar_size}@{item.dist_bar_spacing_m:.2f}, {layers} ชั้น)",
                bar_size=item.dist_bar_size,
                color_hex="#2563eb",
                bar_count_per_unit=bars_d * layers,
                unit_count=n,
                cut_length_m=cut_d,
                total_length_m=tot_len_d,
                weight_per_m=wpm_d,
                net_weight_kg=net_kg_d,
                waste_pct=waste_d,
                gross_weight_kg=gross_kg_d,
                formula_steps=[
                    f"1) ความยาวตัดต่อเส้น = {w:.2f} + งอขอ 2 ปลาย ({2*settings.hook_d*dia_d:.3f}) = {cut_d:.3f} ม./เส้น",
                    f"2) คิดที่ 1 ชุด = (floor(({slope_len:.3f}+{land_len:.2f})/{item.dist_bar_spacing_m:.2f})+1 = {bars_d} เส้น/ชั้น) × {layers} ชั้น × {cut_d:.3f} ม. = {len_1_d:.2f} ม./ชุด ({kg_1_d:.2f} กก./ชุด)",
                    f"3) คูณจำนวน {n} ชุด = {len_1_d:.2f} × {n} = {tot_len_d:.2f} ม. ({bars_d * layers * n} เส้น)",
                    f"4) น้ำหนักสุทธิรวม {n} ชุด = {kg_1_d:.2f} × {n} = {net_kg_d:.2f} กก.",
                ],
                polylines=polylines_d,
            )
        )

    return model


def build_rebar_3d_model(
    item: Union[FootingItem, ColumnItem, BeamItem, SlabItem, StairItem],
    settings: ProjectSettings,
) -> Rebar3DModel:
    """Dispatch helper returning a Rebar3DModel for any supported RC structural element."""
    if isinstance(item, FootingItem):
        return build_footing_3d(item, settings)
    if isinstance(item, ColumnItem):
        return build_column_3d(item, settings)
    if isinstance(item, BeamItem):
        return build_beam_3d(item, settings)
    if isinstance(item, SlabItem):
        return build_slab_3d(item, settings)
    if isinstance(item, StairItem):
        return build_stair_3d(item, settings)
    raise TypeError(f"ไม่รองรับการแสดงเหล็กเสริม 3 มิติสำหรับชนิด {type(item).__name__}")
