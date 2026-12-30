"""Stage 2 Sub-Tab: 10m Rebar Cutting Stock Plan, Visual Bar Strips & Offcut Reuse Marking."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.models import Project
from ..engines.rebar_cutting import (
    ProjectCuttingReport,
    StockBarPlan,
    optimize_project_rebar_cutting,
)


_CUT_PALETTE = [
    "#2563eb",  # blue
    "#7c3aed",  # violet
    "#0891b2",  # cyan
    "#d97706",  # amber-dark
    "#0284c7",  # sky
    "#4f46e5",  # indigo
]


class BarStripWidget(QWidget):
    """Visual 10-meter rebar cutting bar showing each cut piece, reused offcuts (♻), and leftover."""

    def __init__(self, bar: StockBarPlan, parent=None) -> None:
        super().__init__(parent)
        self.bar = bar
        self.setMinimumHeight(28)
        self.setMinimumWidth(260)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(2, 4, -2, -4)
        total_w = float(rect.width())
        h = float(rect.height())
        stock = max(0.01, float(self.bar.stock_length_m))

        # Background frame
        p.fillRect(rect, QColor("#e2e8f0"))
        font = QFont("Tahoma", 8)
        font.setBold(True)
        p.setFont(font)

        x = float(rect.left())
        for idx, cut in enumerate(self.bar.cuts):
            seg_w = max(2.0, (cut.length_m / stock) * total_w)
            seg_rect = QRectF(x, float(rect.top()), seg_w, h)
            color = QColor("#059669") if cut.reused_from_offcut else QColor(_CUT_PALETTE[idx % len(_CUT_PALETTE)])
            p.fillRect(seg_rect, color)
            p.setPen(QPen(QColor("#ffffff"), 1))
            p.drawRect(seg_rect)
            if seg_w >= 46:
                prefix = "♻ " if cut.reused_from_offcut else ""
                p.setPen(QColor("#ffffff"))
                p.drawText(
                    seg_rect.adjusted(2, 0, -2, 0),
                    Qt.AlignmentFlag.AlignCenter,
                    f"{prefix}{cut.element_code}:{cut.length_m:.2f}m",
                )
            x += seg_w

        # Leftover segment
        rem_w = float(rect.right()) - x
        if self.bar.leftover_m > 0.005 and rem_w > 1.5:
            rem_rect = QRectF(x, float(rect.top()), rem_w, h)
            if self.bar.leftover_status == "usable_offcut":
                bg, fg, label = QColor("#fef3c7"), QColor("#92400e"), f"🏷 {self.bar.leftover_m:.2f}m"
            else:
                bg, fg, label = QColor("#fee2e2"), QColor("#991b1b"), f"เศษ {self.bar.leftover_m:.2f}m"
            p.fillRect(rem_rect, bg)
            p.setPen(QPen(fg, 1, Qt.PenStyle.DashLine))
            p.drawRect(rem_rect)
            if rem_w >= 42:
                p.setPen(fg)
                p.drawText(rem_rect, Qt.AlignmentFlag.AlignCenter, label)

        p.end()


class _MetricCard(QFrame):
    def __init__(self, title: str, accent: str = "#1e3a5f", parent=None) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            "background: #ffffff; border: 1px solid #cbd5e1; border-radius: 7px;"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(2)
        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("color: #475569; font-size: 8.5pt; border: none;")
        self.lbl_val = QLabel("-")
        self.lbl_val.setStyleSheet(f"color: {accent}; font-size: 12pt; font-weight: bold; border: none;")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setStyleSheet("color: #64748b; font-size: 8pt; border: none;")
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_val)
        lay.addWidget(self.lbl_sub)

    def set_data(self, value: str, sub: str = "") -> None:
        self.lbl_val.setText(value)
        self.lbl_sub.setText(sub)


def _ro_item(text: str, right: bool = False, bold: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if right:
        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    if bold:
        f = QFont()
        f.setBold(True)
        it.setFont(f)
    return it


class RebarCuttingPlanTab(QWidget):
    """Interactive 10m Stock-Bar Cutting Schedule, Offcut Reuse Tracker & Full-Bar Weight Summary."""

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self._report: Optional[ProjectCuttingReport] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # Engineering rule notice + filter bar
        top = QFrame()
        top.setStyleSheet(
            "background: #f0fdf4; border: 1px solid #86efac; border-radius: 6px;"
        )
        tlay = QHBoxLayout(top)
        tlay.setContentsMargins(10, 6, 10, 6)
        lbl_rule = QLabel(
            "<b>กติกาตัดเหล็กมาตรฐาน 10 ม.:</b> ไม่อนุญาตให้นำเศษสั้นไปต่อทาบทำเหล็กยาว "
            "(เช่น ตัด 9 ม. เหลือเศษ 1 ม. จะไม่นำไปต่อเป็น 5 ม. แต่นำไปใช้เฉพาะจุดที่ยาว ≤ 1 ม.) "
            "พร้อมทำเครื่องหมาย <b>♻ ใช้เศษ</b> และ <b>🏷 เศษเก็บไว้ใช้ต่อ</b>"
        )
        lbl_rule.setWordWrap(True)
        lbl_rule.setStyleSheet("color: #166534; font-size: 9pt; border: none;")
        tlay.addWidget(lbl_rule, stretch=1)

        tlay.addWidget(QLabel("กรองขนาดเหล็ก:"))
        self.cb_size = QComboBox()
        self.cb_size.setMinimumWidth(110)
        tlay.addWidget(self.cb_size)
        root.addWidget(top)

        # KPI Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self.kpi_bars = _MetricCard("จำนวนเส้นเต็มมาตรฐาน (10 ม.)", "#1e3a5f")
        self.kpi_full_kg = _MetricCard("น้ำหนักรวมจากเส้นเต็ม (สั่งซื้อจริง)", "#0f766e")
        self.kpi_net_kg = _MetricCard("น้ำหนักเหล็กใช้จริงสุทธิ", "#2563eb")
        self.kpi_leftover = _MetricCard("เหลือเศษรวมทั้งหมด (ม. / กก.)", "#b45309")
        self.kpi_reused = _MetricCard("เศษที่นำกลับมาใช้ต่อได้ ♻", "#059669")
        for card in (
            self.kpi_bars,
            self.kpi_full_kg,
            self.kpi_net_kg,
            self.kpi_leftover,
            self.kpi_reused,
        ):
            kpi_row.addWidget(card, stretch=1)
        root.addLayout(kpi_row)

        # Sub-tabs inside Cutting Plan
        self.tabs = QTabWidget()

        # Tab A: Summary by Bar Size
        self.tbl_summary = QTableWidget(0, 11)
        self.tbl_summary.setHorizontalHeaderLabels([
            "ขนาด",
            "ชั้นคุณภาพ",
            "กก./ม.",
            "ใช้จริงสุทธิ (ม.)",
            "น้ำหนักสุทธิ (กก.)",
            "เส้นเต็ม (10 ม.)",
            "น้ำหนักเส้นเต็ม (กก.)",
            "♻ เศษใช้ต่อ (ม.)",
            "เหลือเศษ (ม.)",
            "น้ำหนักเศษ (กก.)",
            "% เศษจริง",
        ])
        self._style_table(self.tbl_summary)
        self.tabs.addTab(self.tbl_summary, "📊 สรุปน้ำหนักเส้นเต็ม & เศษเหล็กรายขนาด")

        # Tab B: Visual 10m Cutting Patterns
        self.tbl_patterns = QTableWidget(0, 7)
        self.tbl_patterns.setHorizontalHeaderLabels([
            "ขนาด / แบบ",
            "จำนวน (เส้น)",
            "แผนผังตัดบนเส้นเต็ม 10 ม. (สีเขียว ♻ = ใช้เศษ)",
            "รายละเอียดท่อนตัด",
            "ใช้ไป (ม.)",
            "เหลือ/เส้น (ม.)",
            "สถานะ / เครื่องหมายเก็บเศษ",
        ])
        self._style_table(self.tbl_patterns)
        self.tbl_patterns.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tabs.addTab(self.tbl_patterns, "✂️ แผนตัดเส้นเต็ม 10 ม. & เครื่องหมายเศษ")

        # Tab C: Offcut Reuse Records
        self.tbl_reuse = QTableWidget(0, 7)
        self.tbl_reuse.setHorizontalHeaderLabels([
            "ขนาด",
            "เศษต้นทาง",
            "เศษก่อนใช้ (ม.)",
            "นำไปใช้ต่อที่จุด ♻",
            "ความยาวที่ใช้ (ม.)",
            "เหลือหลังใช้ (ม.)",
            "จำนวนครั้ง (ประหยัด ม.)",
        ])
        self._style_table(self.tbl_reuse)
        self.tabs.addTab(self.tbl_reuse, "♻ รายการเครื่องหมายนำเศษเหล็กไปใช้ต่อ")

        root.addWidget(self.tabs, stretch=1)

        self.cb_size.currentIndexChanged.connect(self._render_tables)
        self.refresh()

    @staticmethod
    def _style_table(tbl: QTableWidget) -> None:
        tbl.setAlternatingRowColors(True)
        tbl.horizontalHeader().setStretchLastSection(True)
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        tbl.verticalHeader().setVisible(False)

    def set_project(self, project: Project) -> None:
        self.project = project
        self.refresh()

    def refresh(self) -> None:
        self._report = optimize_project_rebar_cutting(self.project)
        rep = self._report

        # Populate size filter without firing signal
        prev = self.cb_size.currentData()
        self.cb_size.blockSignals(True)
        self.cb_size.clear()
        self.cb_size.addItem("ทุกขนาด", "")
        for sz in rep.by_size.keys():
            self.cb_size.addItem(sz, sz)
        if prev:
            idx = self.cb_size.findData(prev)
            if idx >= 0:
                self.cb_size.setCurrentIndex(idx)
        self.cb_size.blockSignals(False)

        # Update KPIs
        waste_pct = (
            (rep.total_leftover_weight_kg / rep.total_net_weight_kg * 100.0)
            if rep.total_net_weight_kg > 0
            else 0.0
        )
        self.kpi_bars.set_data(
            f"{rep.total_full_bars:,} เส้น",
            f"ความยาวเต็มรวม {rep.total_full_bars_length_m:,.1f} ม.",
        )
        self.kpi_full_kg.set_data(
            f"{rep.total_full_bars_weight_kg:,.1f} กก.",
            "คิดจากเส้นเต็ม 10 ม. ทั้งหมด",
        )
        self.kpi_net_kg.set_data(
            f"{rep.total_net_weight_kg:,.1f} กก.",
            f"ความยาวตัดจริง {rep.total_net_length_m:,.1f} ม.",
        )
        self.kpi_leftover.set_data(
            f"{rep.total_leftover_length_m:,.1f} ม. ({rep.total_leftover_weight_kg:,.1f} กก.)",
            f"เก็บใช้ต่อได้ {rep.total_usable_offcut_length_m:,.1f} ม. | เศษทิ้ง {rep.total_scrap_length_m:,.1f} ม. ({waste_pct:.1f}%)",
        )
        self.kpi_reused.set_data(
            f"{rep.total_reused_pieces:,} ท่อน ({rep.total_reused_length_m:,.1f} ม.)",
            f"ประหยัดน้ำหนักเหล็ก {rep.total_reused_weight_kg:,.1f} กก.",
        )

        self._render_tables()

    def _render_tables(self) -> None:
        if self._report is None:
            return
        rep = self._report
        size_filter = self.cb_size.currentData() or ""
        sizes: List[str] = [s for s in rep.by_size.keys() if not size_filter or s == size_filter]

        # 1. Summary Table
        self.tbl_summary.setRowCount(len(sizes) + (1 if sizes else 0))
        sub_bg = QBrush(QColor("#f1f5f9"))
        for r, sz in enumerate(sizes):
            cr = rep.by_size[sz]
            vals = [
                (cr.bar_size, False, True),
                (cr.grade, False, False),
                (f"{cr.weight_per_m:.3f}", True, False),
                (f"{cr.net_length_m:,.2f}", True, False),
                (f"{cr.net_weight_kg:,.2f}", True, False),
                (f"{cr.full_bars_count:,}", True, True),
                (f"{cr.full_bars_weight_kg:,.2f}", True, True),
                (f"{cr.reused_offcut_length_m:,.2f}", True, False),
                (f"{cr.leftover_length_m:,.2f}", True, True),
                (f"{cr.leftover_weight_kg:,.2f}", True, True),
                (f"{cr.actual_waste_pct:.1f}%", True, False),
            ]
            for c, (txt, ralign, bold) in enumerate(vals):
                self.tbl_summary.setItem(r, c, _ro_item(txt, ralign, bold))

        if sizes:
            tr = len(sizes)
            tot_net_m = sum(rep.by_size[s].net_length_m for s in sizes)
            tot_net_kg = sum(rep.by_size[s].net_weight_kg for s in sizes)
            tot_bars = sum(rep.by_size[s].full_bars_count for s in sizes)
            tot_full_kg = sum(rep.by_size[s].full_bars_weight_kg for s in sizes)
            tot_reused_m = sum(rep.by_size[s].reused_offcut_length_m for s in sizes)
            tot_left_m = sum(rep.by_size[s].leftover_length_m for s in sizes)
            tot_left_kg = sum(rep.by_size[s].leftover_weight_kg for s in sizes)
            tot_wpct = (tot_left_kg / tot_net_kg * 100.0) if tot_net_kg > 0 else 0.0
            tot_vals = [
                ("รวมทั้งหมด", False),
                ("", False),
                ("", True),
                (f"{tot_net_m:,.2f}", True),
                (f"{tot_net_kg:,.2f}", True),
                (f"{tot_bars:,}", True),
                (f"{tot_full_kg:,.2f}", True),
                (f"{tot_reused_m:,.2f}", True),
                (f"{tot_left_m:,.2f}", True),
                (f"{tot_left_kg:,.2f}", True),
                (f"{tot_wpct:.1f}%", True),
            ]
            for c, (txt, ralign) in enumerate(tot_vals):
                it = _ro_item(txt, ralign, True)
                it.setBackground(sub_bg)
                self.tbl_summary.setItem(tr, c, it)

        # 2. Cutting Patterns Table with Visual Bar Strips
        patterns = [(sz, pat) for sz in sizes for pat in rep.by_size[sz].patterns]
        self.tbl_patterns.setRowCount(len(patterns))
        for r, (sz, pat) in enumerate(patterns):
            b = pat.sample_bar
            cut_desc = " + ".join(
                f"{'♻ ' if c.reused_from_offcut else ''}{c.element_code} ({c.length_m:.2f} ม.)"
                for c in b.cuts
            )
            status = (
                b.leftover_tag
                if b.leftover_status == "usable_offcut"
                else ("พอดีเส้น" if b.leftover_status == "none" else "เศษทิ้ง (< 0.50 ม.)")
            )
            self.tbl_patterns.setItem(r, 0, _ro_item(f"{sz} #{pat.pattern_no}", False, True))
            self.tbl_patterns.setItem(r, 1, _ro_item(f"× {pat.repeat_count:,}", True, True))
            self.tbl_patterns.setCellWidget(r, 2, BarStripWidget(b))
            self.tbl_patterns.setItem(r, 3, _ro_item(cut_desc, False, False))
            self.tbl_patterns.setItem(r, 4, _ro_item(f"{b.used_length_m:.2f}", True, False))
            self.tbl_patterns.setItem(r, 5, _ro_item(f"{b.leftover_m:.2f}", True, True))
            st_item = _ro_item(status, False, b.leftover_status == "usable_offcut")
            if b.leftover_status == "usable_offcut":
                st_item.setForeground(QBrush(QColor("#b45309")))
            elif b.leftover_status == "scrap":
                st_item.setForeground(QBrush(QColor("#991b1b")))
            else:
                st_item.setForeground(QBrush(QColor("#059669")))
            self.tbl_patterns.setItem(r, 6, st_item)
            self.tbl_patterns.setRowHeight(r, 34)

        # 3. Offcut Reuse Records Table
        reuses = [rec for sz in sizes for rec in rep.by_size[sz].reuse_records]
        self.tbl_reuse.setRowCount(len(reuses))
        for r, rec in enumerate(reuses):
            saved_m = rec.used_length_m * rec.repeat_count
            vals = [
                (rec.bar_size, False, True),
                (rec.source_label, False, False),
                (f"{rec.offcut_before_m:.2f}", True, False),
                (f"♻ {rec.target_label}", False, True),
                (f"{rec.used_length_m:.2f}", True, True),
                (f"{rec.remaining_after_m:.2f}", True, False),
                (f"{rec.repeat_count} ครั้ง ({saved_m:.2f} ม.)", True, True),
            ]
            for c, (txt, ralign, bold) in enumerate(vals):
                it = _ro_item(txt, ralign, bold)
                if c == 3:
                    it.setForeground(QBrush(QColor("#059669")))
                self.tbl_reuse.setItem(r, c, it)
