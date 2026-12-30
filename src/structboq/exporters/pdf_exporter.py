"""Thai-ready PDF & Printable HTML BOQ Report exporter.

Renders crisp Unicode Thai typography via PySide6 QTextDocument + QPrinter (HarfBuzz),
guaranteeing proper Thai vowel/tone-mark placement on Windows, macOS, and Linux.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Union

from ..core.models import Project
from ..engines.boq_engine import BOQSummary


def _esc(text: object) -> str:
    return html.escape("" if text is None else str(text))


def build_boq_html(project: Project, summary: BOQSummary) -> str:
    """Build a print-ready A4 Thai HTML report containing BOQ, Rebar, and Steel summaries."""
    info = project.info

    # BOQ table rows
    boq_rows_html = []
    current_cat = None
    for line in summary.boq_lines:
        if line.category != current_cat:
            current_cat = line.category
            boq_rows_html.append(
                f'<tr class="cat-row"><td colspan="10">{_esc(current_cat)}</td></tr>'
            )
        boq_rows_html.append(
            "<tr>"
            f'<td class="c">{_esc(line.item_no)}</td>'
            f'<td>{_esc(line.description)}</td>'
            f'<td class="r">{line.quantity:,.2f}</td>'
            f'<td class="c">{_esc(line.unit)}</td>'
            f'<td class="r">{line.material_unit_price:,.2f}</td>'
            f'<td class="r">{line.material_total:,.2f}</td>'
            f'<td class="r">{line.labor_unit_price:,.2f}</td>'
            f'<td class="r">{line.labor_total:,.2f}</td>'
            f'<td class="r b">{line.total_price:,.2f}</td>'
            f'<td class="small">{_esc(line.remarks)}</td>'
            "</tr>"
        )

    # Rebar table rows (full 10m bars + leftover m & kg)
    rebar_rows_html = []
    for rb in summary.rebar_summary:
        rebar_rows_html.append(
            "<tr>"
            f'<td class="c b">{_esc(rb.size)}</td>'
            f'<td class="c">{_esc(rb.grade)}</td>'
            f'<td class="r">{rb.weight_per_m:.3f}</td>'
            f'<td class="r">{rb.net_length_m:,.2f}</td>'
            f'<td class="r">{rb.net_weight_kg:,.2f}</td>'
            f'<td class="r b">{rb.bars_count:,}</td>'
            f'<td class="r b">{rb.gross_weight_kg:,.2f}</td>'
            f'<td class="r">{rb.reused_offcut_length_m:,.2f}</td>'
            f'<td class="r">{rb.leftover_length_m:,.2f}</td>'
            f'<td class="r">{rb.leftover_weight_kg:,.2f}</td>'
            f'<td class="c">{rb.waste_pct:.1f}%</td>'
            "</tr>"
        )

    # Steel profile table rows
    steel_rows_html = []
    for st in summary.steel_summary:
        steel_rows_html.append(
            "<tr>"
            f'<td class="b">{_esc(st.profile_name)}</td>'
            f'<td>{_esc(st.category)}</td>'
            f'<td class="r">{st.net_length_m:,.2f}</td>'
            f'<td class="r">{st.net_weight_kg:,.2f}</td>'
            f'<td class="r b">{st.gross_weight_kg:,.2f}</td>'
            f'<td class="r b">{st.bars_count:,}</td>'
            f'<td class="r">{st.paint_area_m2:,.2f}</td>'
            "</tr>"
        )

    vat_label = (
        f"ภาษีมูลค่าเพิ่ม VAT {summary.vat_pct:.1f}%"
        if summary.apply_vat
        else "ภาษีมูลค่าเพิ่ม (ไม่คิด VAT)"
    )

    rebar_section = ""
    if rebar_rows_html:
        total_bars = summary.total_rebar_full_bars
        total_net_m = sum(r.net_length_m for r in summary.rebar_summary)
        overall_waste = (
            (summary.total_rebar_leftover_kg / summary.total_rebar_net_kg * 100.0)
            if summary.total_rebar_net_kg > 0
            else 0.0
        )
        rebar_section = f"""
        <h2>ตารางสรุปปริมาณเหล็กเสริมจากแผนตัดเส้นเต็ม 10 ม. (Rebar 10m Cutting &amp; Leftover Summary)</h2>
        <table>
            <thead>
                <tr>
                    <th>ขนาด</th><th>ชั้น</th><th>กก./ม.</th>
                    <th>ใช้จริง (ม.)</th><th>หนักสุทธิ (กก.)</th>
                    <th>เส้นเต็ม 10 ม.</th><th>หนักเส้นเต็ม (กก.)</th>
                    <th>เศษใช้ต่อ ♻ (ม.)</th><th>เหลือเศษ (ม.)</th>
                    <th>หนักเศษ (กก.)</th><th>% เศษ</th>
                </tr>
            </thead>
            <tbody>
                {''.join(rebar_rows_html)}
                <tr class="sub-row">
                    <td colspan="3" class="r">รวมเหล็กเสริมทั้งหมด</td>
                    <td class="r">{total_net_m:,.2f}</td>
                    <td class="r">{summary.total_rebar_net_kg:,.2f}</td>
                    <td class="r">{total_bars:,}</td>
                    <td class="r">{summary.total_rebar_gross_kg:,.2f}</td>
                    <td class="r">{summary.total_rebar_reused_m:,.2f}</td>
                    <td class="r">{summary.total_rebar_leftover_m:,.2f}</td>
                    <td class="r">{summary.total_rebar_leftover_kg:,.2f}</td>
                    <td class="c">{overall_waste:.1f}%</td>
                </tr>
            </tbody>
        </table>
        """

    steel_section = ""
    if steel_rows_html:
        total_st_bars = sum(s.bars_count for s in summary.steel_summary)
        steel_section = f"""
        <h2>ตารางสรุปเหล็กรูปพรรณโครงหลังคา (Structural Steel Summary)</h2>
        <table>
            <thead>
                <tr>
                    <th>หน้าตัดเหล็ก</th><th>ประเภท</th><th>ยาวสุทธิ (ม.)</th>
                    <th>น้ำหนักสุทธิ (กก.)</th><th>น้ำหนักรวมเผื่อ (กก.)</th>
                    <th>สั่งซื้อ (เส้น 6 ม.)</th><th>ทาสีกันสนิม (ตร.ม.)</th>
                </tr>
            </thead>
            <tbody>
                {''.join(steel_rows_html)}
                <tr class="sub-row">
                    <td colspan="4" class="r">รวมน้ำหนักเหล็กรูปพรรณ</td>
                    <td class="r">{summary.total_steel_gross_kg:,.2f}</td>
                    <td class="r">{total_st_bars:,}</td>
                    <td class="r">{sum(s.paint_area_m2 for s in summary.steel_summary):,.2f}</td>
                </tr>
            </tbody>
        </table>
        """

    return f"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8">
<title>รายงาน BOQ — {_esc(info.name)}</title>
<style>
  body {{
    font-family: "Tahoma", "Sarabun", "Loma", "Segoe UI", sans-serif;
    font-size: 9pt;
    color: #0f172a;
    margin: 12px;
  }}
  h1 {{ font-size: 14pt; color: #1e3a5f; margin: 0 0 4px 0; }}
  h2 {{ font-size: 11pt; color: #1e3a5f; margin: 16px 0 6px 0; border-bottom: 1.5px solid #1e3a5f; padding-bottom: 3px; }}
  .meta {{ font-size: 8.5pt; color: #334155; margin-bottom: 10px; line-height: 1.5; }}
  .kpi-table {{ width: 100%; border-collapse: separate; border-spacing: 6px; margin-bottom: 10px; }}
  .kpi-box {{ background: #f1f5f9; border: 1px solid #cbd5e1; padding: 6px 10px; text-align: center; }}
  .kpi-label {{ font-size: 8pt; color: #475569; }}
  .kpi-val {{ font-size: 11pt; font-weight: bold; color: #0f766e; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 10px; }}
  th {{ background: #1e3a5f; color: #ffffff; padding: 5px 4px; font-size: 8.5pt; border: 1px solid #1e3a5f; }}
  td {{ padding: 4px 5px; border: 1px solid #cbd5e1; vertical-align: middle; }}
  .cat-row td {{ background: #dbeafe; color: #1e3a5f; font-weight: bold; }}
  .sub-row td {{ background: #f1f5f9; font-weight: bold; }}
  .grand-row td {{ background: #0f766e; color: #ffffff; font-weight: bold; font-size: 10pt; }}
  .c {{ text-align: center; }}
  .r {{ text-align: right; }}
  .b {{ font-weight: bold; }}
  .small {{ font-size: 7.5pt; color: #475569; }}
  .sig-table {{ margin-top: 24px; border: none; }}
  .sig-table td {{ border: none; text-align: center; padding-top: 24px; width: 33%; }}
</style>
</head>
<body>
  <h1>ใบแสดงรายการวัสดุและราคา งานโครงสร้าง (BOQ)</h1>
  <div class="meta">
    <b>โครงการ:</b> {_esc(info.name)} &nbsp;|&nbsp;
    <b>เจ้าของโครงการ:</b> {_esc(info.owner or '-')} &nbsp;|&nbsp;
    <b>สถานที่:</b> {_esc(info.location or '-')}<br>
    <b>ผู้ประมาณราคา:</b> {_esc(info.estimator or '-')} &nbsp;|&nbsp;
    <b>วันที่:</b> {_esc(info.date_str)} &nbsp;|&nbsp;
    <b>คอนกรีตโครงสร้าง:</b> {_esc(info.concrete_grade)}
  </div>

  <table class="kpi-table">
    <tr>
      <td class="kpi-box"><div class="kpi-label">คอนกรีตรวมเผื่อ</div><div class="kpi-val">{summary.total_concrete_gross_m3:,.2f} ลบ.ม.</div></td>
      <td class="kpi-box"><div class="kpi-label">ไม้แบบรวมเผื่อ</div><div class="kpi-val">{summary.total_formwork_gross_m2:,.2f} ตร.ม.</div></td>
      <td class="kpi-box"><div class="kpi-label">เหล็กเส้นเต็ม 10 ม. ({summary.total_rebar_full_bars:,} เส้น)</div><div class="kpi-val">{summary.total_rebar_gross_kg:,.1f} กก.</div><div class="small">เหลือเศษ {summary.total_rebar_leftover_m:,.1f} ม. ({summary.total_rebar_leftover_kg:,.1f} กก.)</div></td>
      <td class="kpi-box"><div class="kpi-label">เหล็กรูปพรรณรวมเผื่อ</div><div class="kpi-val">{summary.total_steel_gross_kg:,.1f} กก.</div></td>
      <td class="kpi-box"><div class="kpi-label">งบประมาณรวมสุทธิ</div><div class="kpi-val">{summary.grand_total:,.2f} {_esc(info.currency)}</div></td>
    </tr>
  </table>

  <h2>ตารางประมาณราคางานโครงสร้าง (Bill of Quantities)</h2>
  <table>
    <thead>
      <tr>
        <th width="6%">ลำดับ</th>
        <th width="29%">รายการงานโครงสร้าง</th>
        <th width="8%">ปริมาณ</th>
        <th width="6%">หน่วย</th>
        <th width="8%">วัสดุ/หน่วย</th>
        <th width="9%">รวมค่าวัสดุ</th>
        <th width="8%">แรง/หน่วย</th>
        <th width="9%">รวมค่าแรง</th>
        <th width="10%">ราคารวม</th>
        <th width="7%">หมายเหตุ</th>
      </tr>
    </thead>
    <tbody>
      {''.join(boq_rows_html)}
      <tr class="sub-row">
        <td colspan="5" class="r">รวมค่างานต้นทุน (Direct Cost)</td>
        <td class="r">{summary.direct_material_cost:,.2f}</td>
        <td></td>
        <td class="r">{summary.direct_labor_cost:,.2f}</td>
        <td class="r">{summary.direct_total_cost:,.2f}</td>
        <td></td>
      </tr>
      <tr>
        <td colspan="8" class="r">ค่าดำเนินการและกำไร (Overhead &amp; Profit {summary.overhead_profit_pct:.1f}%)</td>
        <td class="r">{summary.overhead_profit_cost:,.2f}</td>
        <td></td>
      </tr>
      <tr class="sub-row">
        <td colspan="8" class="r">รวมราคาก่อนภาษีมูลค่าเพิ่ม</td>
        <td class="r">{summary.subtotal_before_vat:,.2f}</td>
        <td></td>
      </tr>
      <tr>
        <td colspan="8" class="r">{_esc(vat_label)}</td>
        <td class="r">{summary.vat_cost:,.2f}</td>
        <td></td>
      </tr>
      <tr class="grand-row">
        <td colspan="8" class="r">ราคารวมสุทธิทั้งสิ้น (Grand Total - {_esc(info.currency)})</td>
        <td class="r">{summary.grand_total:,.2f}</td>
        <td></td>
      </tr>
    </tbody>
  </table>

  {rebar_section}
  {steel_section}

  <table class="sig-table">
    <tr>
      <td>ลงชื่อ ...........................................<br>({_esc(info.estimator or 'ผู้ประมาณราคา')})<br>ผู้ถอดแบบและประมาณราคา</td>
      <td>ลงชื่อ ...........................................<br>(...........................................)<br>วิศวกรผู้ตรวจสอบ</td>
      <td>ลงชื่อ ...........................................<br>({_esc(info.owner or 'ผู้อนุมัติ')})<br>เจ้าของโครงการ / ผู้อนุมัติ</td>
    </tr>
  </table>
</body>
</html>
"""


def export_boq_to_html(
    project: Project, summary: BOQSummary, filepath: Union[str, Path]
) -> Path:
    """Export printable BOQ report as a standalone UTF-8 HTML file."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_boq_html(project, summary), encoding="utf-8")
    return path


def export_boq_to_pdf(
    project: Project, summary: BOQSummary, filepath: Union[str, Path]
) -> Path:
    """Render the Thai BOQ report to a PDF file using PySide6 QTextDocument + QPrinter."""
    path = Path(filepath)
    if path.suffix.lower() != ".pdf":
        path = path.with_suffix(".pdf")
    path.parent.mkdir(parents=True, exist_ok=True)

    try:
        from PySide6.QtCore import QMarginsF  # type: ignore
        from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument  # type: ignore
        from PySide6.QtPrintSupport import QPrinter  # type: ignore
        from PySide6.QtWidgets import QApplication  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "ต้องติดตั้ง PySide6 เพื่อส่งออกไฟล์ PDF โดยตรง — ติดตั้งด้วย: pip install PySide6"
        ) from exc

    app = QApplication.instance()
    created_app = False
    if app is None:
        app = QApplication([])
        created_app = True

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(path))
    printer.setPageOrientation(QPageLayout.Orientation.Landscape)
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter)

    doc = QTextDocument()
    doc.setHtml(build_boq_html(project, summary))
    doc.print_(printer)

    if created_app:
        app.quit()
    return path
