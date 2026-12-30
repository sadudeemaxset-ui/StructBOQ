"""Master BOQ aggregation engine combining all structural categories."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict, List

from ..core.models import BOQLineItem, Project
from ..core.standards import PILE_PRICE_KEYS
from .beam import BeamResult, calculate_beam
from .column import ColumnResult, calculate_column
from .footing import FootingResult, calculate_footing
from .rebar_cutting import ProjectCuttingReport, optimize_project_rebar_cutting
from .slab_stair import SlabResult, StairResult, calculate_slab, calculate_stair
from .steel_roof import SteelRoofResult, calculate_steel_roof


@dataclass
class RebarSummaryRow:
    """Aggregated rebar quantities per diameter based on real 10m full-bar cutting plans."""

    size: str
    grade: str
    weight_per_m: float
    net_length_m: float
    net_weight_kg: float
    waste_pct: float  # actual cutting leftover % = leftover / net * 100
    gross_length_m: float  # full 10m stock bars length (bars_count * standard_length_m)
    gross_weight_kg: float  # full 10m stock bars weight (kg)
    standard_length_m: float
    bars_count: int  # exact full 10m bars required (no illegal splicing of short offcuts)
    leftover_length_m: float = 0.0
    leftover_weight_kg: float = 0.0
    usable_offcut_length_m: float = 0.0
    usable_offcut_weight_kg: float = 0.0
    scrap_length_m: float = 0.0
    scrap_weight_kg: float = 0.0
    reused_offcut_pieces: int = 0
    reused_offcut_length_m: float = 0.0


@dataclass
class SteelSummaryRow:
    """Aggregated structural steel quantities per profile (including waste & 6m bar count)."""

    profile_name: str
    category: str
    weight_per_m: float
    net_length_m: float
    net_weight_kg: float
    waste_pct: float
    gross_length_m: float
    gross_weight_kg: float
    standard_length_m: float
    bars_count: int
    paint_area_m2: float


@dataclass
class BOQSummary:
    """Complete calculated results for a project."""

    footing_results: List[FootingResult] = field(default_factory=list)
    column_results: List[ColumnResult] = field(default_factory=list)
    beam_results: List[BeamResult] = field(default_factory=list)
    slab_results: List[SlabResult] = field(default_factory=list)
    stair_results: List[StairResult] = field(default_factory=list)
    steel_roof_results: List[SteelRoofResult] = field(default_factory=list)

    rebar_summary: List[RebarSummaryRow] = field(default_factory=list)
    steel_summary: List[SteelSummaryRow] = field(default_factory=list)
    boq_lines: List[BOQLineItem] = field(default_factory=list)
    cutting_report: ProjectCuttingReport = field(default_factory=ProjectCuttingReport)

    # Key KPI totals
    total_concrete_net_m3: float = 0.0
    total_concrete_gross_m3: float = 0.0
    total_formwork_gross_m2: float = 0.0
    total_rebar_net_kg: float = 0.0
    total_rebar_gross_kg: float = 0.0  # total weight of full 10m bars
    total_rebar_full_bars: int = 0
    total_rebar_leftover_m: float = 0.0
    total_rebar_leftover_kg: float = 0.0
    total_rebar_reused_m: float = 0.0
    total_steel_gross_kg: float = 0.0

    # Cost summary (THB)
    direct_material_cost: float = 0.0
    direct_labor_cost: float = 0.0
    direct_total_cost: float = 0.0
    overhead_profit_pct: float = 0.0
    overhead_profit_cost: float = 0.0
    subtotal_before_vat: float = 0.0
    vat_pct: float = 0.0
    apply_vat: bool = True
    vat_cost: float = 0.0
    grand_total: float = 0.0


def calculate_project_boq(project: Project) -> BOQSummary:
    """Compute all element results, 10m cutting plan, rebar/steel summaries, BOQ lines, and grand total."""
    s = project.settings

    footing_res = [calculate_footing(x, s) for x in project.footings]
    column_res = [calculate_column(x, s) for x in project.columns]
    beam_res = [calculate_beam(x, s) for x in project.beams]
    slab_res = [calculate_slab(x, s) for x in project.slabs]
    stair_res = [calculate_stair(x, s) for x in project.stairs]
    roof_res = [calculate_steel_roof(x, s) for x in project.steel_roofs]

    # Run real 10m stock-bar cutting optimization (no splicing short offcuts into long bars)
    cutting_report = optimize_project_rebar_cutting(project)

    # Waste multipliers
    w_conc = 1.0 + s.waste_pct.get("concrete", 5.0) / 100.0
    w_lean = 1.0 + s.waste_pct.get("lean_concrete", 5.0) / 100.0
    w_sand = 1.0 + s.waste_pct.get("sand", 10.0) / 100.0
    w_fw = 1.0 + s.waste_pct.get("formwork", 5.0) / 100.0
    w_plank = 1.0 + s.waste_pct.get("precast_plank", 3.0) / 100.0
    w_wm = 1.0 + s.waste_pct.get("wiremesh", 10.0) / 100.0
    w_steel_pct = s.waste_pct.get("structural_steel", 5.0)

    # Build RebarSummaryRow directly from real 10m cutting report (full-bar weights + leftover m/kg)
    rebar_summary: List[RebarSummaryRow] = []
    for size, cr in cutting_report.by_size.items():
        if cr.net_length_m <= 0:
            continue
        rebar_summary.append(
            RebarSummaryRow(
                size=cr.bar_size,
                grade=cr.grade,
                weight_per_m=cr.weight_per_m,
                net_length_m=cr.net_length_m,
                net_weight_kg=cr.net_weight_kg,
                waste_pct=cr.actual_waste_pct,
                gross_length_m=cr.full_bars_length_m,
                gross_weight_kg=cr.full_bars_weight_kg,
                standard_length_m=cr.stock_length_m,
                bars_count=cr.full_bars_count,
                leftover_length_m=cr.leftover_length_m,
                leftover_weight_kg=cr.leftover_weight_kg,
                usable_offcut_length_m=cr.usable_offcut_length_m,
                usable_offcut_weight_kg=cr.usable_offcut_weight_kg,
                scrap_length_m=cr.scrap_length_m,
                scrap_weight_kg=cr.scrap_weight_kg,
                reused_offcut_pieces=cr.reused_offcut_pieces,
                reused_offcut_length_m=cr.reused_offcut_length_m,
            )
        )

    # Aggregate structural steel by profile
    steel_len_by_profile: Dict[str, float] = {}
    steel_paint_by_profile: Dict[str, float] = {}
    for r in roof_res:
        if r.profile_name and r.total_length_m > 0:
            steel_len_by_profile[r.profile_name] = (
                steel_len_by_profile.get(r.profile_name, 0.0) + r.total_length_m
            )
            steel_paint_by_profile[r.profile_name] = (
                steel_paint_by_profile.get(r.profile_name, 0.0) + r.paint_area_m2
            )

    steel_summary: List[SteelSummaryRow] = []
    for profile_name, net_len in steel_len_by_profile.items():
        spec = s.get_steel(profile_name)
        if not spec:
            continue
        net_kg = net_len * spec.weight_per_m
        mult = 1.0 + w_steel_pct / 100.0
        gross_len = net_len * mult
        gross_kg = net_kg * mult
        bars_count = math.ceil(gross_len / max(0.1, spec.standard_length_m))
        steel_summary.append(
            SteelSummaryRow(
                profile_name=profile_name,
                category=spec.category,
                weight_per_m=spec.weight_per_m,
                net_length_m=net_len,
                net_weight_kg=net_kg,
                waste_pct=w_steel_pct,
                gross_length_m=gross_len,
                gross_weight_kg=gross_kg,
                standard_length_m=spec.standard_length_m,
                bars_count=bars_count,
                paint_area_m2=steel_paint_by_profile.get(profile_name, 0.0),
            )
        )

    # Helper to build BOQ lines with override support
    boq_lines: List[BOQLineItem] = []

    def _add_line(
        item_no: str,
        category: str,
        price_key: str,
        description: str,
        qty: float,
        unit: str,
        remarks: str = "",
        line_override_key: str = "",
    ) -> None:
        if qty <= 1e-6:
            return
        key = line_override_key or f"{category}::{price_key}::{description}"
        if key in project.price_overrides:
            mat_rate, lab_rate = project.price_overrides[key]
        else:
            up = s.get_unit_price(price_key)
            mat_rate, lab_rate = up.material_rate, up.labor_rate
        boq_lines.append(
            BOQLineItem(
                item_no=item_no,
                category=category,
                price_key=key,
                description=description,
                quantity=round(qty, 3),
                unit=unit,
                material_unit_price=mat_rate,
                labor_unit_price=lab_rate,
                remarks=remarks,
            )
        )

    # ------------------------------------------------------------------
    # หมวด 1: งานดิน ฐานราก และเสาเข็ม
    # ------------------------------------------------------------------
    cat1 = "1. งานดิน ฐานราก และเสาเข็ม"
    sub1 = 1
    tot_excav = sum(r.excavation_m3 for r in footing_res)
    tot_backfill = sum(r.backfill_m3 for r in footing_res)
    tot_sand = sum(r.sand_bed_m3 for r in footing_res) * w_sand
    tot_lean = sum(r.lean_concrete_m3 for r in footing_res) * w_lean

    if tot_excav > 0:
        _add_line(f"1.{sub1}", cat1, "excavation", "งานขุดดินฐานราก", tot_excav, "ลบ.ม.")
        sub1 += 1
    if tot_backfill > 0:
        _add_line(
            f"1.{sub1}", cat1, "backfill", "งานดินถมกลับและบดอัดแน่น", tot_backfill, "ลบ.ม."
        )
        sub1 += 1
    if tot_sand > 0:
        _add_line(
            f"1.{sub1}",
            cat1,
            "sand_bed",
            "ทรายหยาบรองก้นฐานรากบดอัดแน่น",
            tot_sand,
            "ลบ.ม.",
            f"รวมเผื่อ {s.waste_pct.get('sand', 10.0):.0f}%",
        )
        sub1 += 1
    if tot_lean > 0:
        _add_line(
            f"1.{sub1}",
            cat1,
            "lean_concrete",
            "คอนกรีตหยาบ 1:3:5 รองก้นฐานราก",
            tot_lean,
            "ลบ.ม.",
            f"รวมเผื่อ {s.waste_pct.get('lean_concrete', 5.0):.0f}%",
        )
        sub1 += 1

    # Aggregate piles by pile_type
    pile_len_by_type: Dict[str, float] = {}
    pile_cnt_total = 0
    for r in footing_res:
        if r.pile_count_total > 0:
            pile_len_by_type[r.pile_type] = (
                pile_len_by_type.get(r.pile_type, 0.0) + r.pile_length_total_m
            )
            pile_cnt_total += r.pile_count_total

    for p_type, p_len in pile_len_by_type.items():
        p_key = PILE_PRICE_KEYS.get(p_type, "pile_i22")
        _add_line(f"1.{sub1}", cat1, p_key, f"{p_type} พร้อมตอก/ติดตั้ง", p_len, "เมตร")
        sub1 += 1
    if pile_cnt_total > 0:
        _add_line(f"1.{sub1}", cat1, "pile_cut", "งานตัดหัวเสาเข็ม", float(pile_cnt_total), "ต้น")
        sub1 += 1

    # ------------------------------------------------------------------
    # หมวด 2: งานคอนกรีตโครงสร้าง
    # ------------------------------------------------------------------
    cat2 = "2. งานคอนกรีตโครงสร้าง"
    sub2 = 1
    conc_footing = sum(r.concrete_m3 for r in footing_res)
    conc_column = sum(r.concrete_m3 for r in column_res)
    conc_beam = sum(r.concrete_m3 for r in beam_res)
    conc_slab_cip = sum(r.concrete_m3 for r in slab_res if r.slab_type != "precast_plank")
    conc_slab_top = sum(r.concrete_m3 for r in slab_res if r.slab_type == "precast_plank")
    conc_stair = sum(r.concrete_m3 for r in stair_res)

    conc_remark = f"กำลังอัด {project.info.concrete_grade} (เผื่อ {s.waste_pct.get('concrete', 5.0):.0f}%)"
    for label, val in (
        ("คอนกรีตโครงสร้างฐานราก", conc_footing),
        ("คอนกรีตโครงสร้างเสาและตอม่อ", conc_column),
        ("คอนกรีตโครงสร้างคาน คสล.", conc_beam),
        ("คอนกรีตโครงสร้างพื้น คสล. หล่อในที่", conc_slab_cip),
        ("คอนกรีตเททับหน้าพื้นสำเร็จรูป (Topping)", conc_slab_top),
        ("คอนกรีตโครงสร้างบันได คสล.", conc_stair),
    ):
        if val > 0:
            _add_line(f"2.{sub2}", cat2, "concrete_struct", label, val * w_conc, "ลบ.ม.", conc_remark)
            sub2 += 1

    # ------------------------------------------------------------------
    # หมวด 3: งานไม้แบบและค้ำยัน
    # ------------------------------------------------------------------
    cat3 = "3. งานไม้แบบและค้ำยัน"
    sub3 = 1
    fw_remark = f"รวมเผื่อ {s.waste_pct.get('formwork', 5.0):.0f}%"
    for p_key, label, val in (
        ("formwork_footing", "ไม้แบบฐานราก", sum(r.formwork_m2 for r in footing_res)),
        ("formwork_column", "ไม้แบบเสาและตอม่อพร้อมค้ำยัน", sum(r.formwork_m2 for r in column_res)),
        ("formwork_beam", "ไม้แบบคาน คสล. พร้อมค้ำยัน", sum(r.formwork_m2 for r in beam_res)),
        ("formwork_slab", "ไม้แบบพื้น คสล. พร้อมค้ำยัน", sum(r.formwork_m2 for r in slab_res)),
        ("formwork_stair", "ไม้แบบบันได คสล. พร้อมค้ำยัน", sum(r.formwork_m2 for r in stair_res)),
    ):
        if val > 0:
            _add_line(f"3.{sub3}", cat3, p_key, label, val * w_fw, "ตร.ม.", fw_remark)
            sub3 += 1

    # ------------------------------------------------------------------
    # หมวด 4: งานเหล็กเสริมคอนกรีต (คิดจากน้ำหนักเส้นเต็ม 10 ม. ตามแผนตัดจริง)
    # ------------------------------------------------------------------
    cat4 = "4. งานเหล็กเสริมคอนกรีต"
    sub4 = 1
    for row in rebar_summary:
        p_key = "rebar_sr24" if row.grade.upper().startswith("SR") else "rebar_sd40"
        desc = (
            f"เหล็กเสริม {row.size} ({row.grade}) — น้ำหนักเส้นเต็ม {row.bars_count:,} เส้น "
            f"(ยาว {row.standard_length_m:.0f} ม. = {row.gross_length_m:,.0f} ม.)"
        )
        rem = (
            f"ใช้จริง {row.net_weight_kg:,.1f} กก. | "
            f"เหลือเศษ {row.leftover_length_m:,.1f} ม. ({row.leftover_weight_kg:,.1f} กก., {row.waste_pct:.1f}%)"
        )
        _add_line(f"4.{sub4}", cat4, p_key, desc, row.gross_weight_kg, "กก.", rem)
        sub4 += 1

    total_rebar_net_kg = sum(r.net_weight_kg for r in rebar_summary)
    total_rebar_gross_kg = sum(r.gross_weight_kg for r in rebar_summary)
    if total_rebar_gross_kg > 0:
        tie_wire_kg = (total_rebar_gross_kg / 1000.0) * s.tie_wire_kg_per_ton
        _add_line(
            f"4.{sub4}",
            cat4,
            "tie_wire",
            "ลวดผูกเหล็กเบอร์ 18",
            tie_wire_kg,
            "กก.",
            f"คิด {s.tie_wire_kg_per_ton:.0f} กก./ตันเหล็ก",
        )
        sub4 += 1

    # ------------------------------------------------------------------
    # หมวด 5: งานแผ่นพื้นสำเร็จรูปและไวร์เมช
    # ------------------------------------------------------------------
    cat5 = "5. งานพื้นสำเร็จรูปและตะแกรงเหล็ก"
    sub5 = 1
    tot_plank = sum(r.precast_plank_m2 for r in slab_res) * w_plank
    if tot_plank > 0:
        _add_line(
            f"5.{sub5}",
            cat5,
            "precast_plank",
            "แผ่นพื้นสำเร็จรูปท้องเรียบหนา 5 ซม. พร้อมติดตั้ง",
            tot_plank,
            "ตร.ม.",
            f"รวมเผื่อ {s.waste_pct.get('precast_plank', 3.0):.0f}%",
        )
        sub5 += 1

    wm_by_type: Dict[str, float] = {}
    for r in slab_res:
        if r.wiremesh_m2 > 0 and r.wiremesh_type:
            wm_by_type[r.wiremesh_type] = wm_by_type.get(r.wiremesh_type, 0.0) + r.wiremesh_m2
    for wm_type, area in wm_by_type.items():
        _add_line(
            f"5.{sub5}",
            cat5,
            "wiremesh",
            f"ตะแกรงเหล็กไวร์เมช {wm_type}",
            area * w_wm,
            "ตร.ม.",
            f"รวมเผื่อซ้อนทาบ {s.waste_pct.get('wiremesh', 10.0):.0f}%",
        )
        sub5 += 1

    # ------------------------------------------------------------------
    # หมวด 6: งานโครงหลังคาเหล็กและวัสดุมุง
    # ------------------------------------------------------------------
    cat6 = "6. งานโครงหลังคาเหล็กและวัสดุมุง"
    sub6 = 1
    for st in steel_summary:
        desc = f"เหล็กรูปพรรณ {st.profile_name} — จำนวน {st.bars_count:,} เส้น (ยาว {st.standard_length_m:.0f} ม.)"
        rem = f"เผื่อ {st.waste_pct:.0f}% (สุทธิ {st.net_weight_kg:,.1f} กก.)"
        _add_line(f"6.{sub6}", cat6, "structural_steel", desc, st.gross_weight_kg, "กก.", rem)
        sub6 += 1

    tot_paint = sum(st.paint_area_m2 for st in steel_summary)
    if tot_paint > 0:
        _add_line(
            f"6.{sub6}", cat6, "steel_paint", "งานทาสีกันสนิมเหล็กโครงหลังคา (2 เที่ยว)", tot_paint, "ตร.ม."
        )
        sub6 += 1

    tot_fascia = sum(r.fascia_length_m for r in roof_res)
    if tot_fascia > 0:
        _add_line(f"6.{sub6}", cat6, "fascia_board", "ไม้เชิงชายพร้อมติดตั้ง", tot_fascia, "เมตร")
        sub6 += 1

    tot_roof_sheet = sum(r.roof_sheet_gross_m2 for r in roof_res)
    if tot_roof_sheet > 0:
        _add_line(
            f"6.{sub6}",
            cat6,
            "roof_sheet",
            "วัสดุมุงหลังคาพร้อมครอบและอุปกรณ์ยึด",
            tot_roof_sheet,
            "ตร.ม.",
            f"รวมเผื่อ {s.waste_pct.get('roof_sheet', 8.0):.0f}%",
        )
        sub6 += 1

    # Totals
    direct_mat = sum(line.material_total for line in boq_lines)
    direct_lab = sum(line.labor_total for line in boq_lines)
    direct_total = direct_mat + direct_lab
    overhead_cost = direct_total * (s.overhead_profit_pct / 100.0)
    subtotal_before_vat = direct_total + overhead_cost
    vat_cost = subtotal_before_vat * (s.vat_pct / 100.0) if s.apply_vat else 0.0
    grand_total = subtotal_before_vat + vat_cost

    total_conc_net = conc_footing + conc_column + conc_beam + conc_slab_cip + conc_slab_top + conc_stair
    total_fw_net = (
        sum(r.formwork_m2 for r in footing_res)
        + sum(r.formwork_m2 for r in column_res)
        + sum(r.formwork_m2 for r in beam_res)
        + sum(r.formwork_m2 for r in slab_res)
        + sum(r.formwork_m2 for r in stair_res)
    )

    return BOQSummary(
        footing_results=footing_res,
        column_results=column_res,
        beam_results=beam_res,
        slab_results=slab_res,
        stair_results=stair_res,
        steel_roof_results=roof_res,
        rebar_summary=rebar_summary,
        steel_summary=steel_summary,
        boq_lines=boq_lines,
        cutting_report=cutting_report,
        total_concrete_net_m3=total_conc_net,
        total_concrete_gross_m3=total_conc_net * w_conc,
        total_formwork_gross_m2=total_fw_net * w_fw,
        total_rebar_net_kg=total_rebar_net_kg,
        total_rebar_gross_kg=total_rebar_gross_kg,
        total_rebar_full_bars=cutting_report.total_full_bars,
        total_rebar_leftover_m=cutting_report.total_leftover_length_m,
        total_rebar_leftover_kg=cutting_report.total_leftover_weight_kg,
        total_rebar_reused_m=cutting_report.total_reused_length_m,
        total_steel_gross_kg=sum(st.gross_weight_kg for st in steel_summary),
        direct_material_cost=direct_mat,
        direct_labor_cost=direct_lab,
        direct_total_cost=direct_total,
        overhead_profit_pct=s.overhead_profit_pct,
        overhead_profit_cost=overhead_cost,
        subtotal_before_vat=subtotal_before_vat,
        vat_pct=s.vat_pct,
        apply_vat=s.apply_vat,
        vat_cost=vat_cost,
        grand_total=grand_total,
    )
