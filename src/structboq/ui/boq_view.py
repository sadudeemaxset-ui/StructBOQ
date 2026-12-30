"""Interactive BOQ & Pricing Dashboard with KPI cards, inline rate editing, and steel schedules."""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.models import BOQLineItem, Project
from ..engines.boq_engine import BOQSummary, calculate_project_boq


class KPICard(QFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("card", "kpi")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(2)
        self.lbl_title = QLabel(title)
        self.lbl_title.setProperty("role", "kpi-title")
        self.lbl_val = QLabel("-")
        self.lbl_val.setProperty("role", "kpi-value")
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_val)

    def set_value(self, text: str) -> None:
        self.lbl_val.setText(text)


class BOQDashboardTab(QWidget):
    """Stage 3: Dedicated BOQ Pricing Dashboard with Pricing Command, editable rates, and schedules."""

    export_excel_requested = Signal()
    export_pdf_requested = Signal()
    data_changed = Signal()

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self._summary: Optional[BOQSummary] = None
        self._row_to_line: Dict[int, BOQLineItem] = {}
        self._updating_table = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Pricing Command Bar (Stage 3 action)
        cmd_frame = QFrame()
        cmd_frame.setStyleSheet(
            "background: #f0fdfa; border: 1px solid #5eead4; border-radius: 6px;"
        )
        cmd_lay = QHBoxLayout(cmd_frame)
        cmd_lay.setContentsMargins(10, 6, 10, 6)
        cmd_lay.addWidget(QLabel("<b>คำสั่งประเมินราคา BOQ:</b>"))
        self.ed_pricing_cmd = QLineEdit()
        self.ed_pricing_cmd.setPlaceholderText(
            "เช่น ประเมินราคาค่าวัสดุ+ค่าแรง ตามราคากลาง + ค่าดำเนินการ 10% + VAT 7%"
        )
        self.btn_run_pricing = QPushButton("▶ เริ่ม/อัปเดตประเมินราคา BOQ")
        self.btn_run_pricing.setProperty("variant", "accent")
        cmd_lay.addWidget(self.ed_pricing_cmd, stretch=1)
        cmd_lay.addWidget(self.btn_run_pricing)
        layout.addWidget(cmd_frame)

        # Command / Estimation State Banner
        self.lbl_command_banner = QLabel("")
        self.lbl_command_banner.setWordWrap(True)
        layout.addWidget(self.lbl_command_banner)

        # KPI Cards Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self.kpi_conc = KPICard("คอนกรีตรวมเผื่อ")
        self.kpi_fw = KPICard("ไม้แบบรวมเผื่อ")
        self.kpi_rebar = KPICard("เหล็กเส้นเต็ม 10 ม. (น้ำหนัก / เหลือเศษ)")
        self.kpi_steel = KPICard("เหล็กรูปพรรณรวมเผื่อ")
        self.kpi_total = KPICard("งบประมาณรวมสุทธิ (Grand Total)")
        for card in (self.kpi_conc, self.kpi_fw, self.kpi_rebar, self.kpi_steel, self.kpi_total):
            kpi_row.addWidget(card, stretch=1)
        layout.addLayout(kpi_row)

        # Sub-tabs: BOQ Pricing | Rebar Order Summary | Steel Profile Summary
        self.sub_tabs = QTabWidget()

        # --- Sub-tab 1: BOQ Table ---
        boq_page = QWidget()
        boq_lay = QVBoxLayout(boq_page)
        boq_lay.setContentsMargins(6, 6, 6, 6)

        hint_bar = QHBoxLayout()
        hint_bar.addWidget(
            QLabel("<b>ดับเบิลคลิกที่ช่อง 'ค่าวัสดุ/หน่วย' หรือ 'ค่าแรง/หน่วย' เพื่อแก้ไขราคาต่อหน่วยได้ทันที</b>")
        )
        hint_bar.addStretch()
        self.btn_reset_prices = QPushButton("รีเซ็ตราคาเริ่มต้น")
        self.btn_reset_prices.setProperty("variant", "secondary")
        self.btn_excel = QPushButton("ส่งออก Excel (.xlsx)")
        self.btn_excel.setProperty("variant", "accent")
        self.btn_pdf = QPushButton("ส่งออก PDF")
        hint_bar.addWidget(self.btn_reset_prices)
        hint_bar.addWidget(self.btn_excel)
        hint_bar.addWidget(self.btn_pdf)
        boq_lay.addLayout(hint_bar)

        self.boq_table = QTableWidget(0, 10)
        self.boq_table.setHorizontalHeaderLabels([
            "ลำดับ",
            "รายการงานโครงสร้าง",
            "ปริมาณ",
            "หน่วย",
            "ค่าวัสดุ/หน่วย",
            "รวมค่าวัสดุ",
            "ค่าแรง/หน่วย",
            "รวมค่าแรง",
            "ราคารวม (บาท)",
            "หมายเหตุ",
        ])
        self.boq_table.setAlternatingRowColors(True)
        self.boq_table.horizontalHeader().setStretchLastSection(True)
        self.boq_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.boq_table.verticalHeader().setVisible(False)
        boq_lay.addWidget(self.boq_table, stretch=1)

        # Pricing summary controls (Overhead/Profit %, VAT)
        foot = QFrame()
        foot.setStyleSheet("background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px;")
        fg = QGridLayout(foot)
        fg.setContentsMargins(12, 8, 12, 8)

        self.sp_oh = QDoubleSpinBox()
        self.sp_oh.setRange(0.0, 50.0)
        self.sp_oh.setSuffix(" %")
        self.sp_oh.setDecimals(1)

        self.chk_vat = QCheckBox("คิดภาษีมูลค่าเพิ่ม VAT")
        self.sp_vat = QDoubleSpinBox()
        self.sp_vat.setRange(0.0, 30.0)
        self.sp_vat.setSuffix(" %")
        self.sp_vat.setDecimals(1)

        self.lbl_direct = QLabel("")
        self.lbl_oh = QLabel("")
        self.lbl_vat = QLabel("")
        self.lbl_grand = QLabel("")
        self.lbl_grand.setStyleSheet("font-size: 13pt; font-weight: bold; color: #0f766e;")

        fg.addWidget(QLabel("ค่าดำเนินการและกำไร (Overhead & Profit):"), 0, 0)
        fg.addWidget(self.sp_oh, 0, 1)
        fg.addWidget(self.chk_vat, 1, 0)
        fg.addWidget(self.sp_vat, 1, 1)

        fg.addWidget(self.lbl_direct, 0, 2, alignment=Qt.AlignmentFlag.AlignRight)
        fg.addWidget(self.lbl_oh, 0, 3, alignment=Qt.AlignmentFlag.AlignRight)
        fg.addWidget(self.lbl_vat, 1, 2, alignment=Qt.AlignmentFlag.AlignRight)
        fg.addWidget(self.lbl_grand, 1, 3, alignment=Qt.AlignmentFlag.AlignRight)
        fg.setColumnStretch(2, 1)
        fg.setColumnStretch(3, 1)
        boq_lay.addWidget(foot)

        self.sub_tabs.addTab(boq_page, "ตาราง BOQ และประมาณราคา")

        # --- Sub-tab 2: Rebar Summary (Full 10m Bars + Leftover m/kg) ---
        rb_page = QWidget()
        rb_lay = QVBoxLayout(rb_page)
        self.rebar_table = QTableWidget(0, 11)
        self.rebar_table.setHorizontalHeaderLabels([
            "ขนาดเหล็ก",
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
        self.rebar_table.setAlternatingRowColors(True)
        self.rebar_table.horizontalHeader().setStretchLastSection(True)
        self.rebar_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.rebar_table.verticalHeader().setVisible(False)
        rb_lay.addWidget(self.rebar_table)
        self.sub_tabs.addTab(rb_page, "สรุปเหล็กเสริม (เส้นเต็ม 10 ม. & เหลือเศษ)")

        # --- Sub-tab 3: Structural Steel Summary ---
        st_page = QWidget()
        st_lay = QVBoxLayout(st_page)
        self.steel_table = QTableWidget(0, 9)
        self.steel_table.setHorizontalHeaderLabels([
            "หน้าตัดเหล็ก",
            "ประเภท",
            "กก./ม.",
            "ความยาวสุทธิ (ม.)",
            "น้ำหนักสุทธิ (กก.)",
            "เผื่อ (%)",
            "น้ำหนักรวมเผื่อ (กก.)",
            "สั่งซื้อ (เส้น 6 ม.)",
            "พื้นที่ทาสี (ตร.ม.)",
        ])
        self.steel_table.setAlternatingRowColors(True)
        self.steel_table.horizontalHeader().setStretchLastSection(True)
        self.steel_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.steel_table.verticalHeader().setVisible(False)
        st_lay.addWidget(self.steel_table)
        self.sub_tabs.addTab(st_page, "สรุปเหล็กรูปพรรณ (จำนวนเส้น 6 ม.)")

        layout.addWidget(self.sub_tabs, stretch=1)

        # Signals
        self.btn_run_pricing.clicked.connect(self._on_run_pricing)
        self.boq_table.itemChanged.connect(self._on_boq_cell_edited)
        self.sp_oh.valueChanged.connect(self._on_factor_changed)
        self.sp_vat.valueChanged.connect(self._on_factor_changed)
        self.chk_vat.stateChanged.connect(self._on_factor_changed)
        self.btn_reset_prices.clicked.connect(self._reset_price_overrides)
        self.btn_excel.clicked.connect(self.export_excel_requested.emit)
        self.btn_pdf.clicked.connect(self.export_pdf_requested.emit)

        self.refresh()

    def _on_run_pricing(self) -> None:
        self.project.estimation_command = self.ed_pricing_cmd.text().strip()
        self.project.is_estimated = True
        self.refresh()
        self.data_changed.emit()

    def set_project(self, project: Project) -> None:
        self.project = project
        self.refresh()

    @property
    def summary(self) -> BOQSummary:
        if self._summary is None:
            self._summary = calculate_project_boq(self.project)
        return self._summary

    def refresh(self) -> None:
        self.ed_pricing_cmd.setText(self.project.estimation_command)
        has_items = any([
            self.project.footings,
            self.project.columns,
            self.project.beams,
            self.project.slabs,
            self.project.stairs,
            self.project.steel_roofs,
        ])
        if not has_items:
            self.lbl_command_banner.setText(
                "⏳ ยังไม่มีปริมาณถอดแบบ — กรุณาแนบแบบและสั่งถอดแบบในแท็บ '1. ใส่แบบ & สั่งถอดแบบ' และตรวจสอบในแท็บ '2. ถอดแบบ' ก่อน"
            )
            self.lbl_command_banner.setStyleSheet(
                "background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; "
                "border-radius: 6px; padding: 8px 12px; font-weight: bold;"
            )
        elif not self.project.is_estimated:
            self.lbl_command_banner.setText(
                "📌 ถอดปริมาณงานเสร็จแล้ว — ระบุคำสั่งประเมินราคาด้านบนแล้วกด '▶ เริ่ม/อัปเดตประเมินราคา BOQ' เพื่อสรุปงบประมาณ"
            )
            self.lbl_command_banner.setStyleSheet(
                "background: #eff6ff; color: #1e3a5f; border: 1px solid #93c5fd; "
                "border-radius: 6px; padding: 8px 12px; font-weight: bold;"
            )
        else:
            cmd_txt = self.project.estimation_command or "ประเมินราคา BOQ ตามปริมาณที่ถอดแบบไว้"
            self.lbl_command_banner.setText(f"✅ ประเมินราคา BOQ แล้ว: {cmd_txt}")
            self.lbl_command_banner.setStyleSheet(
                "background: #ecfdf5; color: #065f46; border: 1px solid #10b981; "
                "border-radius: 6px; padding: 8px 12px; font-weight: bold;"
            )

        self._summary = calculate_project_boq(self.project)
        s = self._summary
        cur = self.project.info.currency

        # Update KPI cards
        self.kpi_conc.set_value(f"{s.total_concrete_gross_m3:,.2f} ลบ.ม.")
        self.kpi_fw.set_value(f"{s.total_formwork_gross_m2:,.2f} ตร.ม.")
        self.kpi_rebar.set_value(
            f"{s.total_rebar_gross_kg:,.1f} กก. ({s.total_rebar_full_bars:,} เส้น | เศษ {s.total_rebar_leftover_kg:,.1f} กก.)"
        )
        self.kpi_steel.set_value(f"{s.total_steel_gross_kg:,.1f} กก.")
        self.kpi_total.set_value(f"{s.grand_total:,.2f} {cur}")

        # Sync factor spinboxes
        self.sp_oh.blockSignals(True)
        self.sp_vat.blockSignals(True)
        self.chk_vat.blockSignals(True)
        self.sp_oh.setValue(self.project.settings.overhead_profit_pct)
        self.sp_vat.setValue(self.project.settings.vat_pct)
        self.chk_vat.setChecked(self.project.settings.apply_vat)
        self.sp_oh.blockSignals(False)
        self.sp_vat.blockSignals(False)
        self.chk_vat.blockSignals(False)

        self.lbl_direct.setText(
            f"ค่างานต้นทุน: {s.direct_total_cost:,.2f} {cur} "
            f"(วัสดุ {s.direct_material_cost:,.2f} + แรง {s.direct_labor_cost:,.2f})"
        )
        self.lbl_oh.setText(f"ดำเนินการ+กำไร ({s.overhead_profit_pct:.1f}%): {s.overhead_profit_cost:,.2f} {cur}")
        self.lbl_vat.setText(f"VAT ({s.vat_pct:.1f}%): {s.vat_cost:,.2f} {cur}")
        self.lbl_grand.setText(f"รวมสุทธิ: {s.grand_total:,.2f} {cur}")

        # Populate BOQ table
        self._updating_table = True
        self._row_to_line.clear()
        self.boq_table.setRowCount(0)

        cat_bg = QBrush(QColor("#dbeafe"))
        cat_fg = QBrush(QColor("#1e3a5f"))
        edit_bg = QBrush(QColor("#fefce8"))
        bold_font = QFont()
        bold_font.setBold(True)

        current_cat = None
        for line in s.boq_lines:
            if line.category != current_cat:
                current_cat = line.category
                r = self.boq_table.rowCount()
                self.boq_table.insertRow(r)
                cat_item = QTableWidgetItem(current_cat)
                cat_item.setFont(bold_font)
                cat_item.setForeground(cat_fg)
                cat_item.setBackground(cat_bg)
                cat_item.setFlags(cat_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.boq_table.setItem(r, 0, cat_item)
                self.boq_table.setSpan(r, 0, 1, 10)

            r = self.boq_table.rowCount()
            self.boq_table.insertRow(r)
            self._row_to_line[r] = line

            cells = [
                (line.item_no, False, False),
                (line.description, False, False),
                (f"{line.quantity:,.2f}", True, False),
                (line.unit, False, False),
                (f"{line.material_unit_price:,.2f}", True, True),
                (f"{line.material_total:,.2f}", True, False),
                (f"{line.labor_unit_price:,.2f}", True, True),
                (f"{line.labor_total:,.2f}", True, False),
                (f"{line.total_price:,.2f}", True, False),
                (line.remarks, False, False),
            ]
            for col, (txt, ralign, editable) in enumerate(cells):
                it = QTableWidgetItem(txt)
                if ralign:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if editable:
                    it.setBackground(edit_bg)
                else:
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if col == 8:
                    it.setFont(bold_font)
                self.boq_table.setItem(r, col, it)

        self._updating_table = False

        # Populate Rebar Summary Table (full 10m bars + leftover m & kg + totals row)
        has_rb = len(s.rebar_summary) > 0
        self.rebar_table.setRowCount(len(s.rebar_summary) + (1 if has_rb else 0))
        sub_bg = QBrush(QColor("#f1f5f9"))
        for r, rb in enumerate(s.rebar_summary):
            vals = [
                (rb.size, False),
                (rb.grade, False),
                (f"{rb.weight_per_m:.3f}", True),
                (f"{rb.net_length_m:,.2f}", True),
                (f"{rb.net_weight_kg:,.2f}", True),
                (f"{rb.bars_count:,}", True),
                (f"{rb.gross_weight_kg:,.2f}", True),
                (f"{rb.reused_offcut_length_m:,.2f}", True),
                (f"{rb.leftover_length_m:,.2f}", True),
                (f"{rb.leftover_weight_kg:,.2f}", True),
                (f"{rb.waste_pct:.1f}%", True),
            ]
            for c, (txt, ralign) in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if ralign:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if c in (5, 6, 8, 9):
                    it.setFont(bold_font)
                self.rebar_table.setItem(r, c, it)

        if has_rb:
            tr = len(s.rebar_summary)
            tot_net_m = sum(r.net_length_m for r in s.rebar_summary)
            tot_wpct = (s.total_rebar_leftover_kg / s.total_rebar_net_kg * 100.0) if s.total_rebar_net_kg > 0 else 0.0
            tot_vals = [
                ("รวมทั้งหมด", False),
                ("", False),
                ("", True),
                (f"{tot_net_m:,.2f}", True),
                (f"{s.total_rebar_net_kg:,.2f}", True),
                (f"{s.total_rebar_full_bars:,}", True),
                (f"{s.total_rebar_gross_kg:,.2f}", True),
                (f"{s.total_rebar_reused_m:,.2f}", True),
                (f"{s.total_rebar_leftover_m:,.2f}", True),
                (f"{s.total_rebar_leftover_kg:,.2f}", True),
                (f"{tot_wpct:.1f}%", True),
            ]
            for c, (txt, ralign) in enumerate(tot_vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                it.setFont(bold_font)
                it.setBackground(sub_bg)
                if ralign:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.rebar_table.setItem(tr, c, it)

        # Populate Steel Profile Summary Table
        self.steel_table.setRowCount(len(s.steel_summary))
        for r, st in enumerate(s.steel_summary):
            vals = [
                (st.profile_name, False),
                (st.category, False),
                (f"{st.weight_per_m:.2f}", True),
                (f"{st.net_length_m:,.2f}", True),
                (f"{st.net_weight_kg:,.2f}", True),
                (f"{st.waste_pct:.0f}%", True),
                (f"{st.gross_weight_kg:,.2f}", True),
                (f"{st.bars_count:,}", True),
                (f"{st.paint_area_m2:,.2f}", True),
            ]
            for c, (txt, ralign) in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if ralign:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.steel_table.setItem(r, c, it)

    def _on_boq_cell_edited(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        row = item.row()
        col = item.column()
        if col not in (4, 6) or row not in self._row_to_line:
            return
        line = self._row_to_line[row]
        try:
            new_val = float(item.text().replace(",", "").strip())
            if new_val < 0:
                raise ValueError
        except ValueError:
            self.refresh()
            return

        mat_rate = new_val if col == 4 else line.material_unit_price
        lab_rate = new_val if col == 6 else line.labor_unit_price
        self.project.price_overrides[line.price_key] = (mat_rate, lab_rate)
        self.refresh()
        self.data_changed.emit()

    def _on_factor_changed(self) -> None:
        self.project.settings.overhead_profit_pct = self.sp_oh.value()
        self.project.settings.vat_pct = self.sp_vat.value()
        self.project.settings.apply_vat = self.chk_vat.isChecked()
        self.refresh()
        self.data_changed.emit()

    def _reset_price_overrides(self) -> None:
        reply = QMessageBox.question(
            self,
            "รีเซ็ตราคา",
            "ล้างราคาที่แก้ไขเองในตาราง BOQ เพื่อกลับไปใช้ราคากลางเริ่มต้นใช่หรือไม่?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.project.price_overrides.clear()
            self.refresh()
            self.data_changed.emit()
