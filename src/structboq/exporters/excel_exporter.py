"""Multi-sheet Excel (.xlsx) BOQ exporter.

Uses `openpyxl` when installed for rich Thai BOQ formatting with live Excel formulas,
styled headers, number formats, and A4 landscape print setup. Includes a valid
pure-Python OOXML (.xlsx) fallback when `openpyxl` is unavailable.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Tuple, Union
from xml.sax.saxutils import escape as xml_escape
import zipfile

from ..core.models import Project
from ..engines.boq_engine import BOQSummary


def export_boq_to_excel(
    project: Project, summary: BOQSummary, filepath: Union[str, Path]
) -> Path:
    """Export complete BOQ, element details, rebar summary, and steel summary to .xlsx."""
    path = Path(filepath)
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")
    path.parent.mkdir(parents=True, exist_ok=True)

    try:
        import openpyxl  # noqa: F401
        return _export_with_openpyxl(project, summary, path)
    except ImportError:
        return _export_ooxml_fallback(project, summary, path)


def _export_with_openpyxl(project: Project, summary: BOQSummary, path: Path) -> Path:
    from openpyxl import Workbook  # type: ignore
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # type: ignore
    from openpyxl.utils import get_column_letter  # type: ignore

    wb = Workbook()

    font_title = Font(name="Tahoma", size=14, bold=True, color="1B365D")
    font_sub = Font(name="Tahoma", size=10, color="334155")
    font_hdr = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
    font_cat = Font(name="Tahoma", size=10, bold=True, color="1B365D")
    font_body = Font(name="Tahoma", size=10, color="0F172A")
    font_bold = Font(name="Tahoma", size=10, bold=True, color="0F172A")
    font_grand = Font(name="Tahoma", size=11, bold=True, color="FFFFFF")

    fill_hdr = PatternFill("solid", fgColor="1E3A5F")
    fill_cat = PatternFill("solid", fgColor="DBEAFE")
    fill_sub = PatternFill("solid", fgColor="F1F5F9")
    fill_grand = PatternFill("solid", fgColor="0F766E")

    thin = Side(style="thin", color="CBD5E1")
    med_navy = Side(style="medium", color="1E3A5F")
    border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    border_total = Border(left=thin, right=thin, top=med_navy, bottom=med_navy)

    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_right = Alignment(horizontal="right", vertical="center")

    # =========================================================================
    # Sheet 1: สรุป BOQ
    # =========================================================================
    ws = wb.active
    ws.title = "สรุป BOQ"
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:J1")
    ws["A1"] = f"ใบแสดงรายการวัสดุและราคา งานโครงสร้าง (BOQ) — {project.info.name}"
    ws["A1"].font = font_title
    ws["A1"].alignment = align_left

    meta = (
        f"เจ้าของโครงการ: {project.info.owner or '-'}   |   "
        f"สถานที่: {project.info.location or '-'}   |   "
        f"ผู้ประมาณราคา: {project.info.estimator or '-'}   |   "
        f"วันที่: {project.info.date_str}   |   คอนกรีต: {project.info.concrete_grade}"
    )
    ws.merge_cells("A2:J2")
    ws["A2"] = meta
    ws["A2"].font = font_sub

    headers = [
        "ลำดับ",
        "รายการงานโครงสร้าง",
        "ปริมาณ",
        "หน่วย",
        "ค่าวัสดุ/หน่วย",
        "รวมค่าวัสดุ",
        "ค่าแรง/หน่วย",
        "รวมค่าแรง",
        "รวมทั้งสิ้น (บาท)",
        "หมายเหตุ",
    ]
    row_idx = 4
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col, value=text)
        cell.font = font_hdr
        cell.fill = fill_hdr
        cell.alignment = align_center
        cell.border = border_cell
    ws.row_dimensions[row_idx].height = 26

    row_idx += 1
    current_cat = None
    data_rows: List[int] = []

    for line in summary.boq_lines:
        if line.category != current_cat:
            current_cat = line.category
            ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=10)
            c = ws.cell(row=row_idx, column=1, value=current_cat)
            c.font = font_cat
            c.fill = fill_cat
            c.alignment = align_left
            for col in range(1, 11):
                ws.cell(row=row_idx, column=col).border = border_cell
                ws.cell(row=row_idx, column=col).fill = fill_cat
            ws.row_dimensions[row_idx].height = 22
            row_idx += 1

        ws.cell(row=row_idx, column=1, value=line.item_no).alignment = align_center
        ws.cell(row=row_idx, column=2, value=line.description).alignment = align_left
        ws.cell(row=row_idx, column=3, value=round(line.quantity, 3)).number_format = "#,##0.00"
        ws.cell(row=row_idx, column=4, value=line.unit).alignment = align_center
        ws.cell(row=row_idx, column=5, value=round(line.material_unit_price, 2)).number_format = "#,##0.00"
        ws.cell(row=row_idx, column=6, value=f"=C{row_idx}*E{row_idx}").number_format = "#,##0.00"
        ws.cell(row=row_idx, column=7, value=round(line.labor_unit_price, 2)).number_format = "#,##0.00"
        ws.cell(row=row_idx, column=8, value=f"=C{row_idx}*G{row_idx}").number_format = "#,##0.00"
        ws.cell(row=row_idx, column=9, value=f"=F{row_idx}+H{row_idx}").number_format = "#,##0.00"
        ws.cell(row=row_idx, column=10, value=line.remarks).alignment = align_left

        for col in range(1, 11):
            cell = ws.cell(row=row_idx, column=col)
            cell.font = font_body
            cell.border = border_cell
            if col in (3, 5, 6, 7, 8, 9):
                cell.alignment = align_right
        data_rows.append(row_idx)
        ws.row_dimensions[row_idx].height = 20
        row_idx += 1

    # Direct cost summary row using SUM over data rows
    row_idx += 1
    direct_row = row_idx
    ws.merge_cells(start_row=direct_row, start_column=1, end_row=direct_row, end_column=5)
    ws.cell(row=direct_row, column=1, value="รวมค่างานต้นทุน (Direct Cost)").alignment = align_right

    if data_rows:
        f_sum = "+".join(f"F{r}" for r in data_rows)
        h_sum = "+".join(f"H{r}" for r in data_rows)
        ws.cell(row=direct_row, column=6, value=f"={f_sum}")
        ws.cell(row=direct_row, column=8, value=f"={h_sum}")
        ws.cell(row=direct_row, column=9, value=f"=F{direct_row}+H{direct_row}")
    else:
        ws.cell(row=direct_row, column=6, value=0.0)
        ws.cell(row=direct_row, column=8, value=0.0)
        ws.cell(row=direct_row, column=9, value=0.0)

    for col in range(1, 11):
        cell = ws.cell(row=direct_row, column=col)
        cell.font = font_bold
        cell.fill = fill_sub
        cell.border = border_total
        if col in (6, 8, 9):
            cell.number_format = "#,##0.00"
            cell.alignment = align_right

    # Overhead & Profit
    oh_row = direct_row + 1
    ws.merge_cells(start_row=oh_row, start_column=1, end_row=oh_row, end_column=8)
    ws.cell(
        row=oh_row,
        column=1,
        value=f"ค่าดำเนินการและกำไร (Overhead & Profit {summary.overhead_profit_pct:.1f}%)",
    ).alignment = align_right
    ws.cell(row=oh_row, column=9, value=f"=I{direct_row}*{summary.overhead_profit_pct / 100.0:.6f}")
    for col in range(1, 11):
        cell = ws.cell(row=oh_row, column=col)
        cell.font = font_body
        cell.border = border_cell
    ws.cell(row=oh_row, column=9).number_format = "#,##0.00"
    ws.cell(row=oh_row, column=9).alignment = align_right

    # Subtotal before VAT
    sub_row = oh_row + 1
    ws.merge_cells(start_row=sub_row, start_column=1, end_row=sub_row, end_column=8)
    ws.cell(row=sub_row, column=1, value="รวมราคาก่อนภาษีมูลค่าเพิ่ม").alignment = align_right
    ws.cell(row=sub_row, column=9, value=f"=I{direct_row}+I{oh_row}")
    for col in range(1, 11):
        cell = ws.cell(row=sub_row, column=col)
        cell.font = font_bold
        cell.fill = fill_sub
        cell.border = border_cell
    ws.cell(row=sub_row, column=9).number_format = "#,##0.00"
    ws.cell(row=sub_row, column=9).alignment = align_right

    # VAT
    vat_row = sub_row + 1
    vat_rate = (summary.vat_pct / 100.0) if summary.apply_vat else 0.0
    vat_label = (
        f"ภาษีมูลค่าเพิ่ม VAT {summary.vat_pct:.1f}%"
        if summary.apply_vat
        else "ภาษีมูลค่าเพิ่ม (ไม่คิด VAT)"
    )
    ws.merge_cells(start_row=vat_row, start_column=1, end_row=vat_row, end_column=8)
    ws.cell(row=vat_row, column=1, value=vat_label).alignment = align_right
    ws.cell(row=vat_row, column=9, value=f"=I{sub_row}*{vat_rate:.6f}")
    for col in range(1, 11):
        cell = ws.cell(row=vat_row, column=col)
        cell.font = font_body
        cell.border = border_cell
    ws.cell(row=vat_row, column=9).number_format = "#,##0.00"
    ws.cell(row=vat_row, column=9).alignment = align_right

    # Grand Total
    grand_row = vat_row + 1
    ws.merge_cells(start_row=grand_row, start_column=1, end_row=grand_row, end_column=8)
    ws.cell(
        row=grand_row,
        column=1,
        value=f"ราคารวมสุทธิทั้งสิ้น (Grand Total - {project.info.currency})",
    ).alignment = align_right
    ws.cell(row=grand_row, column=9, value=f"=I{sub_row}+I{vat_row}")
    ws.row_dimensions[grand_row].height = 26
    for col in range(1, 11):
        cell = ws.cell(row=grand_row, column=col)
        cell.font = font_grand
        cell.fill = fill_grand
        cell.border = border_total
    ws.cell(row=grand_row, column=9).number_format = "#,##0.00"
    ws.cell(row=grand_row, column=9).alignment = align_right

    col_widths = [9, 44, 12, 9, 14, 15, 14, 15, 17, 26]
    for i, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    # =========================================================================
    # Sheet 2: รายละเอียดถอดแบบ
    # =========================================================================
    ws_det = wb.create_sheet("รายละเอียดถอดแบบ")
    det_headers = [
        "หมวด",
        "รหัส",
        "รายการ",
        "จำนวน",
        "คอนกรีตสุทธิ (ลบ.ม.)",
        "ไม้แบบสุทธิ (ตร.ม.)",
        "เหล็กเสริมสุทธิ (กก.)",
        "ดินขุด/พื้นที่/น้ำหนักเหล็ก",
    ]
    for col, text in enumerate(det_headers, start=1):
        c = ws_det.cell(row=1, column=col, value=text)
        c.font = font_hdr
        c.fill = fill_hdr
        c.alignment = align_center
        c.border = border_cell

    r_idx = 2
    for row_vals in _build_detail_rows(summary):
        for col, val in enumerate(row_vals, start=1):
            c = ws_det.cell(row=r_idx, column=col, value=val)
            c.font = font_body
            c.border = border_cell
            if isinstance(val, (int, float)) and col >= 4:
                c.alignment = align_right
                if isinstance(val, float):
                    c.number_format = "#,##0.00"
        r_idx += 1

    for i, w in enumerate([16, 12, 34, 10, 18, 18, 18, 28], start=1):
        ws_det.column_dimensions[get_column_letter(i)].width = w

    # =========================================================================
    # Sheet 3: สรุปเหล็กเสริม (น้ำหนักเส้นเต็ม 10 ม. & เหลือเศษ)
    # =========================================================================
    ws_rb = wb.create_sheet("สรุปเหล็กเสริม")
    rb_headers = [
        "ขนาดเหล็ก",
        "ชั้นคุณภาพ",
        "น้ำหนัก (กก./ม.)",
        "ใช้จริงสุทธิ (ม.)",
        "น้ำหนักสุทธิ (กก.)",
        "จำนวนเส้นเต็ม (10 ม.)",
        "น้ำหนักรวมเส้นเต็ม (กก.)",
        "เศษนำมาใช้ต่อ ♻ (ม.)",
        "เหลือเศษ (ม.)",
        "น้ำหนักเศษ (กก.)",
        "% เศษจริง",
    ]
    for col, text in enumerate(rb_headers, start=1):
        c = ws_rb.cell(row=1, column=col, value=text)
        c.font = font_hdr
        c.fill = fill_hdr
        c.alignment = align_center
        c.border = border_cell

    r_idx = 2
    for rb in summary.rebar_summary:
        vals = [
            rb.size,
            rb.grade,
            rb.weight_per_m,
            round(rb.net_length_m, 2),
            round(rb.net_weight_kg, 2),
            rb.bars_count,
            round(rb.gross_weight_kg, 2),
            round(rb.reused_offcut_length_m, 2),
            round(rb.leftover_length_m, 2),
            round(rb.leftover_weight_kg, 2),
            round(rb.waste_pct, 2),
        ]
        for col, val in enumerate(vals, start=1):
            c = ws_rb.cell(row=r_idx, column=col, value=val)
            c.font = font_body
            c.border = border_cell
            if col >= 3:
                c.alignment = align_right
                c.number_format = "#,##0" if col == 6 else ("#,##0.000" if col == 3 else "#,##0.00")
        r_idx += 1

    ws_rb.cell(row=r_idx, column=1, value="รวมทั้งหมด").font = font_bold
    ws_rb.cell(row=r_idx, column=4, value=round(sum(r.net_length_m for r in summary.rebar_summary), 2)).number_format = "#,##0.00"
    ws_rb.cell(row=r_idx, column=5, value=round(summary.total_rebar_net_kg, 2)).number_format = "#,##0.00"
    ws_rb.cell(row=r_idx, column=6, value=summary.total_rebar_full_bars).number_format = "#,##0"
    ws_rb.cell(row=r_idx, column=7, value=round(summary.total_rebar_gross_kg, 2)).number_format = "#,##0.00"
    ws_rb.cell(row=r_idx, column=8, value=round(summary.total_rebar_reused_m, 2)).number_format = "#,##0.00"
    ws_rb.cell(row=r_idx, column=9, value=round(summary.total_rebar_leftover_m, 2)).number_format = "#,##0.00"
    ws_rb.cell(row=r_idx, column=10, value=round(summary.total_rebar_leftover_kg, 2)).number_format = "#,##0.00"
    overall_waste = (summary.total_rebar_leftover_kg / summary.total_rebar_net_kg * 100.0) if summary.total_rebar_net_kg > 0 else 0.0
    ws_rb.cell(row=r_idx, column=11, value=round(overall_waste, 2)).number_format = "#,##0.00"
    for col in range(1, 12):
        cell = ws_rb.cell(row=r_idx, column=col)
        cell.font = font_bold
        cell.fill = fill_sub
        cell.border = border_total
        if col >= 4:
            cell.alignment = align_right

    for i, w in enumerate([12, 11, 13, 15, 16, 17, 20, 18, 14, 15, 11], start=1):
        ws_rb.column_dimensions[get_column_letter(i)].width = w

    # =========================================================================
    # Sheet 4: สรุปเหล็กรูปพรรณ
    # =========================================================================
    ws_st = wb.create_sheet("สรุปเหล็กรูปพรรณ")
    st_headers = [
        "หน้าตัดเหล็ก",
        "ประเภท",
        "กก./ม.",
        "ความยาวสุทธิ (ม.)",
        "น้ำหนักสุทธิ (กก.)",
        "เผื่อ (%)",
        "น้ำหนักรวมเผื่อ (กก.)",
        "จำนวนสั่งซื้อ (เส้น 6 ม.)",
        "พื้นที่ทาสี (ตร.ม.)",
    ]
    for col, text in enumerate(st_headers, start=1):
        c = ws_st.cell(row=1, column=col, value=text)
        c.font = font_hdr
        c.fill = fill_hdr
        c.alignment = align_center
        c.border = border_cell

    r_idx = 2
    for st in summary.steel_summary:
        vals = [
            st.profile_name,
            st.category,
            st.weight_per_m,
            round(st.net_length_m, 2),
            round(st.net_weight_kg, 2),
            st.waste_pct,
            round(st.gross_weight_kg, 2),
            st.bars_count,
            round(st.paint_area_m2, 2),
        ]
        for col, val in enumerate(vals, start=1):
            c = ws_st.cell(row=r_idx, column=col, value=val)
            c.font = font_body
            c.border = border_cell
            if col >= 3:
                c.alignment = align_right
                c.number_format = "#,##0" if col == 8 else "#,##0.00"
        r_idx += 1

    for i, w in enumerate([22, 16, 10, 16, 16, 10, 18, 20, 16], start=1):
        ws_st.column_dimensions[get_column_letter(i)].width = w

    # =========================================================================
    # Sheet 5: แผนตัดเหล็ก 10 ม. & เครื่องหมายเศษเหล็ก
    # =========================================================================
    ws_cut = wb.create_sheet("แผนตัดเหล็ก 10 ม.")
    cut_rows = _build_cutting_rows(summary)
    for r_i, row_vals in enumerate(cut_rows, start=1):
        for col, val in enumerate(row_vals, start=1):
            c = ws_cut.cell(row=r_i, column=col, value=val)
            if r_i == 1 or (row_vals and str(row_vals[0]).startswith("ขนาดเหล็ก")):
                c.font = font_hdr
                c.fill = fill_hdr
                c.alignment = align_center
            elif row_vals and str(row_vals[0]).startswith("▶"):
                c.font = font_cat
                c.fill = fill_cat
                c.alignment = align_left
            else:
                c.font = font_body
                if isinstance(val, (int, float)):
                    c.alignment = align_right
                    c.number_format = "#,##0" if isinstance(val, int) else "#,##0.00"
                else:
                    c.alignment = align_left
            c.border = border_cell

    for i, w in enumerate([12, 12, 12, 52, 14, 15, 16, 15, 34], start=1):
        ws_cut.column_dimensions[get_column_letter(i)].width = w

    wb.save(str(path))
    return path


def _build_cutting_rows(summary: BOQSummary) -> List[List[Any]]:
    rows: List[List[Any]] = [
        [
            "แบบตัด #",
            "ขนาดเหล็ก",
            "ซ้ำ (เส้น)",
            "รายละเอียดท่อนตัดบนเส้นเต็ม 10 ม. (รวม ♻ ใช้เศษ)",
            "ใช้/เส้น (ม.)",
            "เหลือ/เส้น (ม.)",
            "เหลือรวม (ม.)",
            "น้ำหนักเศษ (กก.)",
            "สถานะ / เครื่องหมายเก็บเศษ",
        ]
    ]
    report = summary.cutting_report
    for size, cr in report.by_size.items():
        for pat in cr.patterns:
            b = pat.sample_bar
            cut_parts = []
            for cut in b.cuts:
                tag = " [♻ใช้เศษ]" if cut.reused_from_offcut else ""
                cut_parts.append(f"{cut.element_code}:{cut.length_m:.2f}ม.{tag}")
            status_text = (
                b.leftover_tag
                if b.leftover_status == "usable_offcut"
                else ("พอดีเส้น" if b.leftover_status == "none" else "เศษทิ้ง (< 0.50 ม.)")
            )
            rows.append([
                f"#{pat.pattern_no}",
                size,
                pat.repeat_count,
                " + ".join(cut_parts),
                round(b.used_length_m, 3),
                round(b.leftover_m, 3),
                round(pat.total_leftover_m, 2),
                round(pat.total_leftover_kg, 2),
                status_text,
            ])

    # Offcut reuse tracking table below
    reuse_all = [rec for cr in report.by_size.values() for rec in cr.reuse_records]
    if reuse_all:
        rows.append([])
        rows.append(["▶ สรุปจุดที่นำเศษเหล็กกลับมาใช้ต่อในโครงการ (♻ Marked Offcut Reuse)"])
        rows.append([
            "ขนาดเหล็ก",
            "เศษต้นทาง",
            "เศษก่อนใช้ (ม.)",
            "นำไปใช้ที่จุด",
            "ใช้ไป (ม.)",
            "เหลือหลังใช้ (ม.)",
            "จำนวน (ครั้ง)",
            "ประหยัดความยาว (ม.)",
            "หมายเหตุ",
        ])
        for rec in reuse_all:
            rows.append([
                rec.bar_size,
                rec.source_label,
                round(rec.offcut_before_m, 2),
                rec.target_label,
                round(rec.used_length_m, 2),
                round(rec.remaining_after_m, 2),
                rec.repeat_count,
                round(rec.used_length_m * rec.repeat_count, 2),
                "ไม่ต่อทาบเศษสั้น — ใช้ตรงขนาดจริง",
            ])
    return rows


def _build_detail_rows(summary: BOQSummary) -> List[List[Any]]:
    rows: List[List[Any]] = []
    for f in summary.footing_results:
        extra = f"ขุดดิน {f.excavation_m3:.2f} ลบ.ม."
        if f.pile_count_total > 0:
            extra += f", เข็ม {f.pile_count_total} ต้น ({f.pile_length_total_m:.1f} ม.)"
        rows.append([
            "ฐานราก", f.code, f.description, f.count,
            round(f.concrete_m3, 3), round(f.formwork_m2, 2),
            round(f.total_rebar_net_kg, 2), extra,
        ])
    for c in summary.column_results:
        rows.append([
            f"เสา ({c.floor_level})", c.code, c.description, c.count,
            round(c.concrete_m3, 3), round(c.formwork_m2, 2),
            round(c.total_rebar_net_kg, 2), "-",
        ])
    for b in summary.beam_results:
        len_each = b.total_length_m / max(1, b.count)
        rows.append([
            f"คาน ({b.floor_level})", b.code, b.description, b.count,
            round(b.concrete_m3, 3), round(b.formwork_m2, 2),
            round(b.total_rebar_net_kg, 2), f"{len_each:.2f} ม./คาน × {b.count} = {b.total_length_m:.2f} ม.",
        ])
    for sl in summary.slab_results:
        extra = f"พื้นที่ {sl.total_area_m2:.2f} ตร.ม."
        if sl.precast_plank_m2 > 0:
            extra += f" (แผ่นพื้น {sl.precast_plank_m2:.2f} ตร.ม.)"
        rows.append([
            f"พื้น ({sl.floor_level})", sl.code, sl.description, sl.count,
            round(sl.concrete_m3, 3), round(sl.formwork_m2, 2),
            round(sl.total_rebar_net_kg, 2), extra,
        ])
    for st in summary.stair_results:
        rows.append([
            "บันได", st.code, st.description, st.count,
            round(st.concrete_m3, 3), round(st.formwork_m2, 2),
            round(st.total_rebar_net_kg, 2), f"ความยาวเอียง {st.slope_length_m:.2f} ม.",
        ])
    for rf in summary.steel_roof_results:
        if rf.roof_sheet_gross_m2 > 0:
            extra = f"หลังคา {rf.roof_sheet_net_m2:.2f} ตร.ม."
        elif rf.fascia_length_m > 0:
            extra = f"เชิงชาย {rf.fascia_length_m:.2f} ม."
        else:
            extra = f"{rf.profile_name}: {rf.net_weight_kg:.2f} กก. ({rf.standard_bars_6m} เส้น)"
        rows.append([
            f"หลังคา ({rf.member_type})", rf.code, rf.description, rf.count,
            0.0, 0.0, 0.0, extra,
        ])
    return rows


# -----------------------------------------------------------------------------
# Pure-Python valid OOXML (.xlsx) fallback writer (used if openpyxl not installed)
# -----------------------------------------------------------------------------
def _col_letter(idx: int) -> str:
    res = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res = chr(65 + rem) + res
    return res


def _sheet_xml(rows: List[List[Any]]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    for r_i, row in enumerate(rows, start=1):
        lines.append(f'<row r="{r_i}">')
        for c_i, val in enumerate(row, start=1):
            ref = f"{_col_letter(c_i)}{r_i}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                lines.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                text = xml_escape("" if val is None else str(val))
                lines.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        lines.append("</row>")
    lines.append("</sheetData></worksheet>")
    return "\n".join(lines)


def _export_ooxml_fallback(project: Project, summary: BOQSummary, path: Path) -> Path:
    boq_rows: List[List[Any]] = [
        [f"ใบแสดงรายการวัสดุและราคา งานโครงสร้าง (BOQ) — {project.info.name}"],
        [f"เจ้าของโครงการ: {project.info.owner or '-'} | วันที่: {project.info.date_str}"],
        [],
        ["ลำดับ", "รายการ", "ปริมาณ", "หน่วย", "ค่าวัสดุ/หน่วย", "รวมค่าวัสดุ", "ค่าแรง/หน่วย", "รวมค่าแรง", "ราคารวม", "หมายเหตุ"],
    ]
    cur_cat = None
    for line in summary.boq_lines:
        if line.category != cur_cat:
            cur_cat = line.category
            boq_rows.append([cur_cat])
        boq_rows.append([
            line.item_no,
            line.description,
            round(line.quantity, 3),
            line.unit,
            round(line.material_unit_price, 2),
            round(line.material_total, 2),
            round(line.labor_unit_price, 2),
            round(line.labor_total, 2),
            round(line.total_price, 2),
            line.remarks,
        ])
    boq_rows.append([])
    boq_rows.append(["", "รวมค่างานต้นทุน (Direct Cost)", "", "", "", round(summary.direct_material_cost, 2), "", round(summary.direct_labor_cost, 2), round(summary.direct_total_cost, 2)])
    boq_rows.append(["", f"ค่าดำเนินการและกำไร ({summary.overhead_profit_pct:.1f}%)", "", "", "", "", "", "", round(summary.overhead_profit_cost, 2)])
    boq_rows.append(["", "ภาษีมูลค่าเพิ่ม (VAT)", "", "", "", "", "", "", round(summary.vat_cost, 2)])
    boq_rows.append(["", "ราคารวมสุทธิ (Grand Total)", "", "", "", "", "", "", round(summary.grand_total, 2)])

    det_rows: List[List[Any]] = [
        ["หมวด", "รหัส", "รายการ", "จำนวน", "คอนกรีตสุทธิ (ลบ.ม.)", "ไม้แบบสุทธิ (ตร.ม.)", "เหล็กเสริมสุทธิ (กก.)", "รายละเอียดเพิ่มเติม"]
    ] + _build_detail_rows(summary)

    rb_rows: List[List[Any]] = [
        ["ขนาดเหล็ก", "ชั้นคุณภาพ", "กก./ม.", "ใช้จริงสุทธิ (ม.)", "หนักสุทธิ (กก.)", "จำนวนเส้นเต็ม (10 ม.)", "หนักรวมเส้นเต็ม (กก.)", "เศษใช้ต่อ ♻ (ม.)", "เหลือเศษ (ม.)", "หนักเศษ (กก.)", "% เศษจริง"]
    ]
    for rb in summary.rebar_summary:
        rb_rows.append([
            rb.size, rb.grade, rb.weight_per_m, round(rb.net_length_m, 2),
            round(rb.net_weight_kg, 2), rb.bars_count, round(rb.gross_weight_kg, 2),
            round(rb.reused_offcut_length_m, 2), round(rb.leftover_length_m, 2),
            round(rb.leftover_weight_kg, 2), round(rb.waste_pct, 2),
        ])
    rb_rows.append([
        "รวมทั้งหมด", "", "",
        round(sum(r.net_length_m for r in summary.rebar_summary), 2),
        round(summary.total_rebar_net_kg, 2),
        summary.total_rebar_full_bars,
        round(summary.total_rebar_gross_kg, 2),
        round(summary.total_rebar_reused_m, 2),
        round(summary.total_rebar_leftover_m, 2),
        round(summary.total_rebar_leftover_kg, 2),
        round((summary.total_rebar_leftover_kg / summary.total_rebar_net_kg * 100.0) if summary.total_rebar_net_kg > 0 else 0.0, 2),
    ])

    st_rows: List[List[Any]] = [
        ["หน้าตัดเหล็ก", "ประเภท", "กก./ม.", "ยาวสุทธิ (ม.)", "หนักสุทธิ (กก.)", "เผื่อ (%)", "หนักรวมเผื่อ (กก.)", "จำนวนเส้น (6 ม.)", "ทาสี (ตร.ม.)"]
    ]
    for st in summary.steel_summary:
        st_rows.append([
            st.profile_name, st.category, st.weight_per_m, round(st.net_length_m, 2),
            round(st.net_weight_kg, 2), st.waste_pct, round(st.gross_weight_kg, 2),
            st.bars_count, round(st.paint_area_m2, 2),
        ])

    cut_rows = _build_cutting_rows(summary)

    sheets: List[Tuple[str, List[List[Any]]]] = [
        ("สรุป BOQ", boq_rows),
        ("รายละเอียดถอดแบบ", det_rows),
        ("สรุปเหล็กเสริม", rb_rows),
        ("สรุปเหล็กรูปพรรณ", st_rows),
        ("แผนตัดเหล็ก 10 ม.", cut_rows),
    ]

    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
    ]
    wb_sheets_xml = []
    wb_rels_xml = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    ]
    for i, (name, _) in enumerate(sheets, start=1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        wb_sheets_xml.append(
            f'<sheet name="{xml_escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        )
        wb_rels_xml.append(
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
        )
    content_types.append("</Types>")
    wb_rels_xml.append("</Relationships>")

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{''.join(wb_sheets_xml)}</sheets></workbook>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "\n".join(content_types))
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", "\n".join(wb_rels_xml))
        for i, (_, rows) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(rows))
    return path
