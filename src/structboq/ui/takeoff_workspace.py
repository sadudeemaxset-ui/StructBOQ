"""Stage 2 Takeoff Workspace with sub-pages for Plan, Section, Detail, and 5 Structural Categories."""

from __future__ import annotations

from pathlib import Path
from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.models import PlanAttachment, Project
from ..engines.boq_engine import calculate_project_boq
from ..importers.plan_loader import PlanDocument
from .element_tabs import BeamTab, ColumnTab, FootingTab, SlabStairTab, SteelRoofTab
from .takeoff_canvas import TakeoffCanvasTab


_ROLE_META = {
    "plan": {
        "title": "หน้าย่อยแบบแปลน (Plan) — ฐานราก / คาน-พื้น / โครงหลังคา",
        "hint": "ใช้สำหรับกำหนดหน้าที่เป็น Plan เพื่อวัดความยาวคาน, วัดพื้นที่พื้น/หลังคา และนับจำนวนเสา/ฐานราก",
        "default_target": "คาน คสล. (ใช้ความยาว ม.)",
    },
    "section": {
        "title": "หน้าย่อยรูปตัด (Section) — ความสูงเสา / ความลึกดินขุด / บันได / ความลาดชันหลังคา",
        "hint": "ใช้สำหรับกำหนดหน้าที่เป็น Section เพื่อวัดความสูงระหว่างชั้น, ระดับดินขุดฐานราก และระยะนอน/สูงบันได",
        "default_target": "เสา คสล. (ใช้จำนวนนับ)",
    },
    "detail": {
        "title": "หน้าย่อยแบบขยาย (Detail) — ขยายฐานราก F1-F2 / เสา C1-C2 / คาน B1-B2 / บันได",
        "hint": "ใช้สำหรับกำหนดหน้าที่เป็น Detail เพื่อตรวจสอบขนาดหน้าตัด ระยะเรียงเหล็กเสริม เหล็กปลอก และระยะทาบ-งอขอ",
        "default_target": "ฐานราก (ใช้จำนวนนับ)",
    },
}


class SheetRoleTakeoffSubTab(QWidget):
    """Sub-page dedicated to Plan, Section, or Detail drawing sheets with sheet-assignment bar."""

    data_changed = Signal()

    def __init__(self, project: Project, role: str, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self.role = role
        meta = _ROLE_META[role]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Sheet assignment bar specific to this role (Plan / Section / Detail)
        bar_frame = QFrame()
        bar_frame.setStyleSheet(
            "background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        bar_lay = QVBoxLayout(bar_frame)
        bar_lay.setContentsMargins(10, 6, 10, 6)
        bar_lay.setSpacing(4)

        top = QHBoxLayout()
        lbl_title = QLabel(f"<b>{meta['title']}</b>")
        lbl_title.setStyleSheet("color: #1e3a5f;")
        top.addWidget(lbl_title)
        top.addStretch()

        top.addWidget(QLabel("เลือกไฟล์ในหมวดนี้:"))
        self.cb_sheet = QComboBox()
        self.cb_sheet.setMinimumWidth(240)
        top.addWidget(self.cb_sheet)

        top.addWidget(QLabel("ระบุหน้า:"))
        self.ed_pages = QLineEdit("1")
        self.ed_pages.setMaximumWidth(70)
        self.ed_pages.setPlaceholderText("เช่น 1-2")
        top.addWidget(self.ed_pages)

        self.btn_load_sheet = QPushButton("เปิดหน้านี้บนพื้นที่วัด")
        self.btn_load_sheet.setProperty("variant", "secondary")
        self.btn_pick_pdf_pages = QPushButton("🔍 สแกน/เลือกหน้า PDF")
        self.btn_pick_pdf_pages.setProperty("variant", "secondary")
        self.btn_assign_new = QPushButton(f"+ เพิ่มไฟล์เป็น {role.title()}")
        self.btn_assign_new.setProperty("variant", "accent")
        top.addWidget(self.btn_load_sheet)
        top.addWidget(self.btn_pick_pdf_pages)
        top.addWidget(self.btn_assign_new)
        bar_lay.addLayout(top)

        hint = QLabel(meta["hint"])
        hint.setStyleSheet("color: #475569; font-size: 9pt;")
        bar_lay.addWidget(hint)
        layout.addWidget(bar_frame)

        # Embedded on-screen takeoff canvas
        self.canvas = TakeoffCanvasTab(project)
        idx = self.canvas.cb_target.findText(meta["default_target"])
        if idx >= 0:
            self.canvas.cb_target.setCurrentIndex(idx)
        layout.addWidget(self.canvas, stretch=1)

        # Signals
        self.cb_sheet.currentIndexChanged.connect(self._on_sheet_selected)
        self.ed_pages.editingFinished.connect(self._on_pages_edited)
        self.btn_load_sheet.clicked.connect(self._load_selected_sheet)
        self.btn_pick_pdf_pages.clicked.connect(self._open_pdf_picker)
        self.btn_assign_new.clicked.connect(self._assign_new_file)
        self.canvas.data_changed.connect(self.data_changed.emit)

        self.refresh()

    def set_project(self, project: Project) -> None:
        self.project = project
        self.canvas.set_project(project)
        self.refresh()

    def _role_plans(self) -> List[PlanAttachment]:
        return [p for p in self.project.attached_plans if p.sheet_role == self.role]

    def refresh(self) -> None:
        self.cb_sheet.blockSignals(True)
        self.cb_sheet.clear()
        plans = self._role_plans()
        if not plans:
            self.cb_sheet.addItem(f"(ยังไม่ได้ระบุหน้า {self.role.title()})", None)
            self.ed_pages.setText("")
        else:
            for p in plans:
                self.cb_sheet.addItem(f"{p.filename} (หน้า {p.page_range})", p.id)
            self.ed_pages.setText(plans[0].page_range)
        self.cb_sheet.blockSignals(False)
        self.canvas.refresh_table()

    def _selected_attachment(self) -> PlanAttachment | None:
        pid = self.cb_sheet.currentData()
        if not pid:
            return None
        for p in self.project.attached_plans:
            if p.id == pid:
                return p
        return None

    def _on_sheet_selected(self) -> None:
        att = self._selected_attachment()
        if att:
            self.ed_pages.setText(att.page_range)

    def _on_pages_edited(self) -> None:
        att = self._selected_attachment()
        if att:
            att.page_range = self.ed_pages.text().strip() or "1"
            self.refresh()
            self.data_changed.emit()

    def _open_pdf_picker(self) -> None:
        """Let user pick/re-assign Plan, Section, Detail pages from any attached multi-page PDF."""
        from ..importers.plan_loader import parse_page_ranges
        from .pdf_page_wizard import PdfPageClassifierDialog

        target_pdf: Path | None = None
        att = self._selected_attachment()
        if att and att.file_type == "pdf" and att.filepath and Path(att.filepath).exists():
            target_pdf = Path(att.filepath)
        if target_pdf is None:
            for a in self.project.attached_plans:
                if a.file_type == "pdf" and a.filepath and Path(a.filepath).exists():
                    target_pdf = Path(a.filepath)
                    break
        if target_pdf is None:
            self._assign_new_file()
            return

        existing_map = {}
        for a in self.project.attached_plans:
            if a.file_type == "pdf" and a.filepath == str(target_pdf):
                for pg in parse_page_ranges(a.page_range):
                    existing_map[pg] = a.sheet_role

        dlg = PdfPageClassifierDialog(
            target_pdf,
            initial_assignments=existing_map or None,
            prompt_reason=f"เลือกหน้าที่ต้องการใช้สำหรับ {self.role.title()} (พร้อมตรวจสอบ Plan / Section / Detail)",
            parent=self,
        )
        if dlg.exec():
            new_atts = dlg.get_role_attachments()
            if new_atts:
                self.project.attached_plans = [
                    a for a in self.project.attached_plans
                    if not (a.file_type == "pdf" and a.filepath == str(target_pdf))
                ]
                self.project.attached_plans.extend(new_atts)
                self.refresh()
                self._load_selected_sheet()
                self.data_changed.emit()

    def _load_selected_sheet(self) -> None:
        from ..importers.plan_loader import parse_page_ranges

        att = self._selected_attachment()
        if not att:
            # If a multi-page PDF exists in another role, offer to pick which page to use here!
            other_pdfs = [
                a for a in self.project.attached_plans
                if a.file_type == "pdf" and a.filepath and Path(a.filepath).exists()
            ]
            if other_pdfs:
                reply = QMessageBox.question(
                    self,
                    f"ยังไม่ได้ระบุหน้า {self.role.title()}",
                    f"ยังไม่ได้ระบุว่าจะใช้หน้า {self.role.title()} จากไฟล์ '{other_pdfs[0].filename}' ที่หน้าไหน\n"
                    "ต้องการเปิดหน้าต่างเลือกหน้า PDF ตอนนี้หรือไม่?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self._open_pdf_picker()
                return
            QMessageBox.information(
                self, "แจ้งเตือน", f"ยังไม่มีไฟล์ที่ระบุเป็น {self.role.title()} — กดปุ่ม '+ เพิ่มไฟล์' ด้านขวา"
            )
            return
        if att.file_type not in ("pdf", "image") or not att.filepath or not Path(att.filepath).exists():
            QMessageBox.information(
                self,
                "เปิดไฟล์แบบ",
                f"รายการ '{att.filename}' เป็นไฟล์ตัวอย่างหรือไฟล์ CAD — สามารถใช้ปุ่ม 'เปิดไฟล์แบบ PDF / รูปภาพ' "
                "เพื่อเลือกไฟล์ภาพ/PDF จริงจากเครื่องได้",
            )
            return
        pages = parse_page_ranges(att.page_range)
        first_pg = pages[0] if pages else 1
        self.canvas.load_plan_file(att.filepath, initial_page=first_pg, highlight_pages=pages)

    def _assign_new_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"เลือกไฟล์แบบสำหรับหน้า {self.role.title()}",
            "",
            "แบบแปลน (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp)",
        )
        if not path:
            return
        p = Path(path)
        ext = p.suffix.lower()
        ftype = "pdf" if ext == ".pdf" else "image"
        page_range = "1"
        summary = f"{self.role.title()}: รูปภาพแบบแปลน"
        if ftype == "pdf":
            try:
                with PlanDocument(p) as doc:
                    if doc.page_count > 1:
                        from .pdf_page_wizard import PdfPageClassifierDialog

                        dlg = PdfPageClassifierDialog(
                            p,
                            prompt_reason=f"พบ PDF {doc.page_count} หน้า — กรุณาระบุว่าหน้าไหนเป็น Plan, Section และ Detail",
                            parent=self,
                        )
                        if dlg.exec():
                            new_atts = dlg.get_role_attachments()
                            if new_atts:
                                self.project.attached_plans.extend(new_atts)
                                self.refresh()
                                self._load_selected_sheet()
                                self.data_changed.emit()
                                return
                    page_range = f"1-{doc.page_count}" if doc.page_count > 1 else "1"
                    summary = f"{self.role.title()}: PDF {doc.page_count} หน้า"
            except Exception as exc:
                summary = f"PDF ({exc})"

        self.project.attached_plans.append(
            PlanAttachment(
                filepath=str(p),
                filename=p.name,
                file_type=ftype,
                sheet_role=self.role,
                page_range=page_range,
                summary=summary,
            )
        )
        self.refresh()
        self.cb_sheet.setCurrentIndex(self.cb_sheet.count() - 1)
        self._load_selected_sheet()
        self.data_changed.emit()


class TakeoffWorkspaceTab(QWidget):
    """Stage 2 unified Structural Takeoff workspace (Plan / Section / Detail + 5 Category Tables)."""

    proceed_to_pricing_requested = Signal()
    data_changed = Signal()

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # Top Takeoff Command & Proceed-to-Pricing Bar
        top_bar = QFrame()
        top_bar.setStyleSheet(
            "background: #eff6ff; border: 1px solid #93c5fd; border-radius: 7px;"
        )
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(12, 8, 12, 8)

        info_col = QVBoxLayout()
        self.lbl_takeoff_cmd = QLabel("")
        self.lbl_takeoff_cmd.setStyleSheet("font-weight: bold; color: #1e3a5f;")
        self.lbl_takeoff_qty = QLabel("")
        self.lbl_takeoff_qty.setStyleSheet("color: #334155; font-size: 9.5pt;")
        info_col.addWidget(self.lbl_takeoff_cmd)
        info_col.addWidget(self.lbl_takeoff_qty)
        tb_lay.addLayout(info_col, stretch=1)

        self.btn_go_pricing = QPushButton("ขั้นตอนถัดไป: ไปหน้าประเมินราคา BOQ  →")
        self.btn_go_pricing.setMinimumHeight(38)
        self.btn_go_pricing.setStyleSheet(
            "QPushButton { background-color: #0f766e; color: #ffffff; font-weight: bold; "
            "border-radius: 6px; padding: 8px 16px; }"
            "QPushButton:hover { background-color: #115e59; }"
        )
        tb_lay.addWidget(self.btn_go_pricing)
        root.addWidget(top_bar)

        # Sub-tabs inside Takeoff: Plan | Section | Detail | 5 Structural Categories
        self.sub_tabs = QTabWidget()

        self.plan_sub = SheetRoleTakeoffSubTab(project, "plan")
        self.section_sub = SheetRoleTakeoffSubTab(project, "section")
        self.detail_sub = SheetRoleTakeoffSubTab(project, "detail")

        from .cutting_plan_view import RebarCuttingPlanTab
        from .rebar_3d_viewer import Rebar3DSubTab

        self.rebar_3d_sub = Rebar3DSubTab(project)
        self.cutting_sub = RebarCuttingPlanTab(project)

        # 5 Structural Category Tables container
        cat_container = QWidget()
        cat_lay = QVBoxLayout(cat_container)
        cat_lay.setContentsMargins(4, 4, 4, 4)
        self.cat_tabs = QTabWidget()
        self.footing_tab = FootingTab(project)
        self.column_tab = ColumnTab(project)
        self.beam_tab = BeamTab(project)
        self.slab_stair_tab = SlabStairTab(project)
        self.steel_roof_tab = SteelRoofTab(project)

        self.cat_tabs.addTab(self.footing_tab, "1. ฐานราก / เสาเข็ม")
        self.cat_tabs.addTab(self.column_tab, "2. เสา / ตอม่อ")
        self.cat_tabs.addTab(self.beam_tab, "3. คาน คสล.")
        self.cat_tabs.addTab(self.slab_stair_tab, "4. พื้น & บันได")
        self.cat_tabs.addTab(self.steel_roof_tab, "5. โครงหลังคาเหล็ก")
        cat_lay.addWidget(self.cat_tabs)

        self.sub_tabs.addTab(self.plan_sub, "📐 แบบแปลน (Plan)")
        self.sub_tabs.addTab(self.section_sub, "📏 รูปตัด (Section)")
        self.sub_tabs.addTab(self.detail_sub, "🔍 แบบขยาย (Detail)")
        self.sub_tabs.addTab(self.rebar_3d_sub, "🧊 เหล็กเสริม 3 มิติ & วิธีคำนวณ")
        self.sub_tabs.addTab(self.cutting_sub, "✂️ แผนตัดเหล็ก 10 ม. & เศษเหล็ก")
        self.sub_tabs.addTab(cat_container, "📋 ตารางถอดปริมาณ (5 หมวด)")
        root.addWidget(self.sub_tabs, stretch=1)

        # Signals
        self.btn_go_pricing.clicked.connect(self.proceed_to_pricing_requested.emit)
        for sub in (
            self.plan_sub,
            self.section_sub,
            self.detail_sub,
            self.footing_tab,
            self.column_tab,
            self.beam_tab,
            self.slab_stair_tab,
            self.steel_roof_tab,
        ):
            sub.data_changed.connect(self._on_sub_changed)

        self.refresh()

    def set_project(self, project: Project) -> None:
        self.project = project
        for sub in (
            self.plan_sub,
            self.section_sub,
            self.detail_sub,
            self.rebar_3d_sub,
            self.cutting_sub,
            self.footing_tab,
            self.column_tab,
            self.beam_tab,
            self.slab_stair_tab,
            self.steel_roof_tab,
        ):
            sub.set_project(project)
        self.refresh()

    def refresh(self) -> None:
        for sub in (
            self.plan_sub,
            self.section_sub,
            self.detail_sub,
            self.rebar_3d_sub,
            self.cutting_sub,
            self.footing_tab,
            self.column_tab,
            self.beam_tab,
            self.slab_stair_tab,
            self.steel_roof_tab,
        ):
            sub.refresh()

        cmd = self.project.takeoff_command or "ยังไม่ได้ระบุคำสั่งถอดแบบ — กลับไปแท็บ 1 หรือกรอกตารางถอดปริมาณด้านล่าง"
        n_plan = sum(1 for p in self.project.attached_plans if p.sheet_role == "plan")
        n_sec = sum(1 for p in self.project.attached_plans if p.sheet_role == "section")
        n_det = sum(1 for p in self.project.attached_plans if p.sheet_role == "detail")
        self.lbl_takeoff_cmd.setText(
            f"📌 คำสั่งถอดแบบ: {cmd}   [Plan: {n_plan} | Section: {n_sec} | Detail: {n_det}]"
        )
        s = calculate_project_boq(self.project)
        self.lbl_takeoff_qty.setText(
            f"สรุปปริมาณถอดแบบปัจจุบัน: คอนกรีต {s.total_concrete_gross_m3:,.2f} ลบ.ม.  |  "
            f"ไม้แบบ {s.total_formwork_gross_m2:,.2f} ตร.ม.  |  "
            f"เหล็กเส้นเต็ม 10 ม.: {s.total_rebar_full_bars:,} เส้น ({s.total_rebar_gross_kg:,.1f} กก., "
            f"เหลือเศษ {s.total_rebar_leftover_m:,.1f} ม. / {s.total_rebar_leftover_kg:,.1f} กก.)  |  "
            f"เหล็กรูปพรรณ {s.total_steel_gross_kg:,.1f} กก."
        )

    def load_initial_sheets(self) -> None:
        """Auto-load the first visual sheet into Plan/Section/Detail canvases on their assigned pages."""
        from ..importers.plan_loader import parse_page_ranges

        for sub in (self.plan_sub, self.section_sub, self.detail_sub):
            att = sub._selected_attachment()
            if att and att.file_type in ("pdf", "image") and att.filepath and Path(att.filepath).exists():
                pages = parse_page_ranges(att.page_range)
                first_pg = pages[0] if pages else 1
                sub.canvas.load_plan_file(att.filepath, initial_page=first_pg, highlight_pages=pages)

    def _on_sub_changed(self) -> None:
        self.refresh()
        self.data_changed.emit()
