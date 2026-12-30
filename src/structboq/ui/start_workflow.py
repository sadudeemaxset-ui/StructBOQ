"""Step 1 Start Screen: Attach structural drawings (Plan/Section/Detail) and issue Takeoff command."""

from __future__ import annotations

from pathlib import Path
import tempfile
from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.models import PlanAttachment, Project
from ..importers.cad_importer import create_sample_dxf, import_cad_file
from ..importers.plan_loader import PlanDocument


SHEET_ROLE_OPTIONS = [
    ("plan", "Plan (แบบแปลน)"),
    ("section", "Section (รูปตัด)"),
    ("detail", "Detail (แบบขยาย)"),
]


def _guess_sheet_role(filename: str) -> str:
    low = filename.lower()
    if any(k in low for k in ("sec", "section", "รูปตัด", "ตัด")):
        return "section"
    if any(k in low for k in ("det", "detail", "ขยาย", "rebar", "schedule", "ตาราง")):
        return "detail"
    return "plan"


class PlanDropFrame(QFrame):
    """Drag-and-drop intake zone for PDF, Image, and CAD (.DXF/.DWG) drawing sheets."""

    files_dropped = Signal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            "QFrame { background: #f8fafc; border: 2px dashed #1e3a5f; border-radius: 10px; padding: 12px; }"
            "QFrame:hover { background: #eff6ff; }"
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)


class StartWorkflowTab(QWidget):
    """Stage 1: Attach drawings, tag Plan / Section / Detail sheets, and issue Takeoff Command."""

    start_takeoff_requested = Signal(bool)  # True = demo full house takeoff
    data_changed = Signal()

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self._demo_mode = False
        self._populating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(12)

        # Header Banner
        hdr = QFrame()
        hdr.setStyleSheet(
            "background: #1e3a5f; color: #ffffff; border-radius: 8px; padding: 10px 14px;"
        )
        hlay = QVBoxLayout(hdr)
        hlay.setSpacing(2)
        title = QLabel("ขั้นตอนที่ 1: ใส่แบบก่อสร้าง และสั่งเริ่มถอดแบบโครงสร้าง (Takeoff First)")
        title.setStyleSheet("font-size: 13pt; font-weight: bold; color: #ffffff;")
        subtitle = QLabel(
            "1) แนบไฟล์แบบแปลนและระบุประเภทหน้า (Plan / Section / Detail)   →   "
            "2) ระบุคำสั่งถอดแบบแล้วกด 'เริ่มถอดแบบ'   →   3) ไปหน้าประเมินราคา BOQ ในขั้นถัดไป"
        )
        subtitle.setStyleSheet("font-size: 9.5pt; color: #cbd5e1;")
        hlay.addWidget(title)
        hlay.addWidget(subtitle)
        root.addWidget(hdr)

        body = QHBoxLayout()
        body.setSpacing(12)

        # LEFT COLUMN: Drawing Intake + Plan/Section/Detail tagging
        left_grp = QGroupBox("1. ใส่แบบก่อสร้าง และระบุประเภทหน้า (Plan / Section / Detail)")
        left_lay = QVBoxLayout(left_grp)
        left_lay.setSpacing(8)

        self.drop_zone = PlanDropFrame()
        dz_lay = QVBoxLayout(self.drop_zone)
        dz_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_lbl = QLabel(
            "<b>ลากไฟล์แบบก่อสร้างมาวางที่นี่ หรือเลือกแนบแยกตามประเภทแบบ</b><br>"
            "<span style='color:#475569;'>รองรับ PDF (ระบุช่วงหน้าได้), รูปภาพ (PNG/JPG/TIFF) และ CAD (.DXF / .DWG)</span>"
        )
        dz_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_lay.addWidget(dz_lbl)

        btn_row0 = QHBoxLayout()
        self.btn_add_multi_pdf = QPushButton("📄 + แนบไฟล์ PDF รวมหลายหน้า (สแกนแยก Plan / Section / Detail อัตโนมัติ)")
        self.btn_add_multi_pdf.setProperty("variant", "accent")
        self.btn_add_multi_pdf.setMinimumHeight(34)
        btn_row0.addWidget(self.btn_add_multi_pdf)
        dz_lay.addLayout(btn_row0)

        btn_row1 = QHBoxLayout()
        self.btn_add_plan = QPushButton("+ แนบหน้า Plan (แปลน)")
        self.btn_add_plan.setProperty("variant", "secondary")
        self.btn_add_sec = QPushButton("+ แนบหน้า Section (รูปตัด)")
        self.btn_add_sec.setProperty("variant", "secondary")
        self.btn_add_det = QPushButton("+ แนบหน้า Detail (แบบขยาย)")
        self.btn_add_det.setProperty("variant", "secondary")
        btn_row1.addWidget(self.btn_add_plan)
        btn_row1.addWidget(self.btn_add_sec)
        btn_row1.addWidget(self.btn_add_det)
        dz_lay.addLayout(btn_row1)

        btn_row2 = QHBoxLayout()
        self.btn_add_cad = QPushButton("+ แนบไฟล์ CAD (.DXF/.DWG)")
        self.btn_add_cad.setProperty("variant", "secondary")
        self.btn_demo = QPushButton("แนบชุดแบบตัวอย่างครบ (Plan + Section + Detail + DXF)")
        self.btn_demo.setProperty("variant", "secondary")
        btn_row2.addWidget(self.btn_add_cad)
        btn_row2.addWidget(self.btn_demo)
        dz_lay.addLayout(btn_row2)
        left_lay.addWidget(self.drop_zone)

        # Attached sheet table with editable Role & Page Range
        list_hdr = QHBoxLayout()
        list_hdr.addWidget(QLabel("<b>รายการแบบที่แนบ (เปลี่ยนประเภท Plan/Section/Detail และช่วงหน้าได้โดยตรง):</b>"))
        list_hdr.addStretch()
        self.btn_split_pdf = QPushButton("🔍 สแกน/เลือกหน้า PDF")
        self.btn_split_pdf.setProperty("variant", "secondary")
        self.btn_remove_plan = QPushButton("ลบไฟล์ที่เลือก")
        self.btn_remove_plan.setProperty("variant", "danger")
        list_hdr.addWidget(self.btn_split_pdf)
        list_hdr.addWidget(self.btn_remove_plan)
        left_lay.addLayout(list_hdr)

        self.plan_table = QTableWidget(0, 5)
        self.plan_table.setHorizontalHeaderLabels([
            "ชื่อไฟล์แบบ",
            "ชนิดไฟล์",
            "ประเภทแบบ (Role)",
            "หน้า (เช่น 1-2)",
            "รายละเอียด",
        ])
        self.plan_table.setAlternatingRowColors(True)
        self.plan_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.plan_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.plan_table.horizontalHeader().setStretchLastSection(True)
        self.plan_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.plan_table.verticalHeader().setVisible(False)
        left_lay.addWidget(self.plan_table, stretch=1)

        body.addWidget(left_grp, stretch=3)

        # RIGHT COLUMN: Takeoff Command & Structural Scope (NO pricing yet)
        right_grp = QGroupBox("2. คำสั่งถอดแบบโครงสร้าง (Takeoff Command)")
        right_lay = QVBoxLayout(right_grp)
        right_lay.setSpacing(10)

        right_lay.addWidget(QLabel("<b>หมวดงานโครงสร้างที่ต้องการถอดแบบ:</b>"))
        cat_card = QFrame()
        cat_card.setStyleSheet(
            "QFrame { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 7px; }"
        )
        cat_grid = QGridLayout(cat_card)
        cat_grid.setContentsMargins(10, 8, 10, 8)
        cat_grid.setHorizontalSpacing(14)
        cat_grid.setVerticalSpacing(6)
        self.chk_footing = QCheckBox("ฐานราก / เสาเข็ม / ดินขุด")
        self.chk_column = QCheckBox("เสา และ ตอม่อ คสล.")
        self.chk_beam = QCheckBox("คาน คสล.")
        self.chk_slab = QCheckBox("พื้น (หล่อในที่/สำเร็จรูป) & บันได")
        self.chk_roof = QCheckBox("โครงหลังคาเหล็ก & วัสดุมุง")
        self._cat_checks = [
            ("footing", self.chk_footing),
            ("column", self.chk_column),
            ("beam", self.chk_beam),
            ("slab_stair", self.chk_slab),
            ("steel_roof", self.chk_roof),
        ]
        for idx, (_, chk) in enumerate(self._cat_checks):
            chk.setChecked(True)
            chk.setStyleSheet("color: #0f172a; font-weight: 600;")
            cat_grid.addWidget(chk, idx // 2, idx % 2)
        right_lay.addWidget(cat_card)

        spec_row = QHBoxLayout()
        spec_row.addWidget(QLabel("กำลังอัดคอนกรีตตามแบบ:"))
        self.cb_grade = QComboBox()
        self.cb_grade.setEditable(True)
        self.cb_grade.addItems(["240 ksc (Cube)", "280 ksc (Cube)", "210 ksc (Cube)", "320 ksc (Cube)"])
        spec_row.addWidget(self.cb_grade, stretch=1)
        right_lay.addLayout(spec_row)

        right_lay.addWidget(QLabel("<b>คำสั่งถอดแบบ / ข้อกำหนดจากแบบโครงสร้าง:</b>"))
        self.ed_command = QTextEdit()
        self.ed_command.setPlaceholderText(
            "พิมพ์คำสั่งถอดแบบโครงสร้าง เช่น:\n"
            "- ถอดแบบบ้าน คสล. 2 ชั้น จากแปลน S-01..S-02, รูปตัด S-03, แบบขยาย S-04\n"
            "- ฐานรากใช้เข็มไอ I-22 ยาว 18 ม., พื้นชั้น 1-2 เป็นพื้นสำเร็จรูป + ห้องน้ำหล่อในที่\n"
            "- ถอดปริมาณคอนกรีต ไม้แบบ เหล็กเสริม และโครงหลังคาเหล็กก่อนส่งไปประเมินราคา"
        )
        self.ed_command.setMinimumHeight(105)
        right_lay.addWidget(self.ed_command, stretch=1)

        preset_row = QHBoxLayout()
        btn_p1 = QPushButton("ถอดแบบครบ 5 หมวด")
        btn_p1.setProperty("variant", "secondary")
        btn_p2 = QPushButton("เฉพาะโครงสร้าง คสล.")
        btn_p2.setProperty("variant", "secondary")
        btn_p1.clicked.connect(
            lambda: self.ed_command.setPlainText(
                "ถอดแบบโครงสร้างบ้านพักอาศัย คสล. 2 ชั้น ครบ 5 หมวด (Plan แปลนพื้น-คาน, Section รูปตัดความสูงเสา-บันได, Detail ขยายเหล็กฐานราก-เสา-คาน)"
            )
        )
        btn_p2.clicked.connect(
            lambda: self.ed_command.setPlainText(
                "ถอดแบบเฉพาะโครงสร้าง คสล. (ฐานราก เสา คาน พื้น บันได) ยังไม่รวมโครงหลังคาเหล็ก"
            )
        )
        preset_row.addWidget(QLabel("คำสั่งด่วน:"))
        preset_row.addWidget(btn_p1)
        preset_row.addWidget(btn_p2)
        preset_row.addStretch()
        right_lay.addLayout(preset_row)

        note_lbl = QLabel(
            "<i>หมายเหตุ: ขั้นตอนนี้ใช้สำหรับถอดปริมาณงานและตรวจสอบหน้า Plan / Section / Detail ก่อน "
            "จากนั้นจึงกดไปหน้า '3. ประเมินราคา BOQ' ในขั้นตอนถัดไป</i>"
        )
        note_lbl.setWordWrap(True)
        note_lbl.setStyleSheet("color: #475569; font-size: 9pt;")
        right_lay.addWidget(note_lbl)

        # Primary Start Takeoff CTA
        self.btn_start = QPushButton("▶  เริ่มถอดแบบโครงสร้าง (Start Takeoff)")
        self.btn_start.setMinimumHeight(44)
        self.btn_start.setStyleSheet(
            "QPushButton { background-color: #1e3a5f; color: #ffffff; font-size: 11.5pt; "
            "font-weight: bold; border-radius: 7px; padding: 10px; }"
            "QPushButton:hover { background-color: #274c7d; }"
        )
        right_lay.addWidget(self.btn_start)

        body.addWidget(right_grp, stretch=2)
        root.addLayout(body, stretch=1)

        # Wiring
        self.drop_zone.files_dropped.connect(lambda paths: self._handle_paths(paths, role_override=None))
        self.btn_add_multi_pdf.clicked.connect(self._browse_multi_pdf)
        self.btn_add_plan.clicked.connect(lambda: self._browse_visual("plan"))
        self.btn_add_sec.clicked.connect(lambda: self._browse_visual("section"))
        self.btn_add_det.clicked.connect(lambda: self._browse_visual("detail"))
        self.btn_add_cad.clicked.connect(self._browse_cad)
        self.btn_demo.clicked.connect(self._attach_demo_set)
        self.btn_split_pdf.clicked.connect(self._open_pdf_classifier_for_selected)
        self.btn_remove_plan.clicked.connect(self._remove_selected_plan)
        self.plan_table.itemChanged.connect(self._on_page_range_edited)
        self.btn_start.clicked.connect(self._on_start_clicked)

        self.refresh()

    def set_project(self, project: Project) -> None:
        self.project = project
        self._demo_mode = False
        self.refresh()

    def refresh(self) -> None:
        self._populating = True
        self.cb_grade.setCurrentText(self.project.info.concrete_grade)
        self.ed_command.setPlainText(self.project.takeoff_command)

        enabled = set(self.project.enabled_categories)
        for key, chk in self._cat_checks:
            chk.setChecked(key in enabled)

        plans = self.project.attached_plans
        self.plan_table.setRowCount(len(plans))
        type_labels = {"pdf": "PDF", "image": "รูปภาพ", "cad": "CAD"}
        for r, p in enumerate(plans):
            it_name = QTableWidgetItem(p.filename)
            it_name.setFlags(it_name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_type = QTableWidgetItem(type_labels.get(p.file_type, p.file_type))
            it_type.setFlags(it_type.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_pages = QTableWidgetItem(p.page_range or "1")
            it_sum = QTableWidgetItem(p.summary)
            it_sum.setFlags(it_sum.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.plan_table.setItem(r, 0, it_name)
            self.plan_table.setItem(r, 1, it_type)

            cb_role = QComboBox()
            for role_key, role_label in SHEET_ROLE_OPTIONS:
                cb_role.addItem(role_label, role_key)
            idx = next((i for i, (k, _) in enumerate(SHEET_ROLE_OPTIONS) if k == p.sheet_role), 0)
            cb_role.setCurrentIndex(idx)
            cb_role.currentIndexChanged.connect(
                lambda _i, row_idx=r, combo=cb_role: self._on_role_changed(row_idx, combo)
            )
            self.plan_table.setCellWidget(r, 2, cb_role)

            self.plan_table.setItem(r, 3, it_pages)
            self.plan_table.setItem(r, 4, it_sum)
            self.plan_table.setRowHeight(r, 34)
        self._populating = False

    def _on_role_changed(self, row_idx: int, combo: QComboBox) -> None:
        if self._populating or not (0 <= row_idx < len(self.project.attached_plans)):
            return
        self.project.attached_plans[row_idx].sheet_role = combo.currentData()
        self.data_changed.emit()

    def _on_page_range_edited(self, item: QTableWidgetItem) -> None:
        if self._populating or item.column() != 3:
            return
        r = item.row()
        if 0 <= r < len(self.project.attached_plans):
            self.project.attached_plans[r].page_range = item.text().strip() or "1"
            self.data_changed.emit()

    def _browse_multi_pdf(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "เลือกไฟล์ PDF แบบก่อสร้าง (รองรับหลายหน้า — สแกนแยก Plan/Section/Detail อัตโนมัติ)",
            "",
            "ไฟล์ PDF (*.pdf)",
        )
        if paths:
            self._handle_paths(paths, role_override=None)

    def _browse_visual(self, role: str) -> None:
        role_title = dict(SHEET_ROLE_OPTIONS).get(role, role)
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            f"เลือกไฟล์แบบ {role_title} (PDF หรือรูปภาพ)",
            "",
            "แบบแปลน (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp)",
        )
        if paths:
            self._handle_paths(paths, role_override=role)

    def _browse_cad(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "เลือกไฟล์ CAD (.DXF / .DWG)", "", "CAD Files (*.dxf *.dwg)"
        )
        if paths:
            self._handle_paths(paths, role_override="plan")

    def _attach_demo_set(self) -> None:
        tmp_dxf = Path(tempfile.gettempdir()) / "structboq_sample_house_2story.dxf"
        create_sample_dxf(tmp_dxf)
        self.project.attached_plans.extend([
            PlanAttachment(
                filepath=str(tmp_dxf),
                filename="S-01_แปลนโครงสร้างชั้น1-2.dxf",
                file_type="cad",
                sheet_role="plan",
                page_range="1-2",
                summary="Plan: ตรวจพบ S-BEAM (54 ม.), S-SLAB (80 ตร.ม.), S-COL (9), S-ROOF (33 ม.)",
            ),
            PlanAttachment(
                filepath="",
                filename="S-03_รูปตัดโครงสร้าง_A-A.pdf",
                file_type="pdf",
                sheet_role="section",
                page_range="3",
                summary="Section: รูปตัดแสดงระดับดินขุด 1.50 ม., ความสูงเสาชั้น 1 (3.20 ม.) / ชั้น 2 (3.00 ม.), บันได",
            ),
            PlanAttachment(
                filepath="",
                filename="S-04_แบบขยายฐานราก_เสา_คาน.pdf",
                file_type="pdf",
                sheet_role="detail",
                page_range="4-5",
                summary="Detail: ตารางและรูปขยาย F1-F2, C1-C2, GB1-B2-RB1, ST1",
            ),
        ])
        self._demo_mode = True
        if not self.ed_command.toPlainText().strip():
            self.ed_command.setPlainText(
                "ถอดแบบโครงสร้างบ้านพักอาศัย คสล. 2 ชั้น ครบ 5 หมวด (Plan แปลนพื้น-คาน, Section รูปตัดความสูงเสา-บันได, Detail ขยายเหล็กฐานราก-เสา-คาน)"
            )
        self.refresh()
        self.data_changed.emit()

    def _classify_multipage_pdf(self, pdf_path: Path, prompt_reason: str = "") -> bool:
        """Open visual page classifier for a multi-page PDF and replace/add role attachments."""
        from ..importers.plan_loader import parse_page_ranges
        from .pdf_page_wizard import PdfPageClassifierDialog

        # Gather any existing assignments for this exact PDF path
        existing_map: dict[int, str] = {}
        for att in self.project.attached_plans:
            if att.file_type == "pdf" and att.filepath == str(pdf_path):
                for pg in parse_page_ranges(att.page_range):
                    existing_map[pg] = att.sheet_role

        dlg = PdfPageClassifierDialog(
            pdf_path,
            initial_assignments=existing_map or None,
            prompt_reason=prompt_reason,
            parent=self,
        )
        if dlg.exec():
            new_atts = dlg.get_role_attachments()
            if new_atts:
                # Remove old entries for this same PDF so there are no duplicates
                self.project.attached_plans = [
                    a for a in self.project.attached_plans
                    if not (a.file_type == "pdf" and a.filepath == str(pdf_path))
                ]
                self.project.attached_plans.extend(new_atts)
                self.refresh()
                self.data_changed.emit()
                return True
        return False

    def _open_pdf_classifier_for_selected(self) -> None:
        row = self.plan_table.currentRow()
        target_pdf: Path | None = None
        if 0 <= row < len(self.project.attached_plans):
            att = self.project.attached_plans[row]
            if att.file_type == "pdf" and att.filepath and Path(att.filepath).exists():
                target_pdf = Path(att.filepath)
        if target_pdf is None:
            # Fallback to first real PDF attached
            for att in self.project.attached_plans:
                if att.file_type == "pdf" and att.filepath and Path(att.filepath).exists():
                    target_pdf = Path(att.filepath)
                    break
        if target_pdf is None:
            QMessageBox.information(
                self, "แจ้งเตือน", "กรุณาแนบไฟล์ PDF จากเครื่องก่อน แล้วจึงกดสแกน/เลือกหน้า PDF"
            )
            return
        self._classify_multipage_pdf(target_pdf)

    def _handle_paths(self, paths: List[str], role_override: str | None) -> None:
        for raw in paths:
            p = Path(raw)
            ext = p.suffix.lower()
            role = role_override or _guess_sheet_role(p.name)
            if ext in (".dxf", ".dwg"):
                try:
                    res = import_cad_file(p)
                    summary = f"CAD: พบ {len(res.layers)} เลเยอร์ ({res.detected_unit_label})"
                    scale = res.unit_scale_to_m
                except Exception as exc:
                    QMessageBox.warning(self, "อ่านไฟล์ CAD ไม่สำเร็จ", f"{p.name}: {exc}")
                    continue
                self.project.attached_plans.append(
                    PlanAttachment(
                        filepath=str(p),
                        filename=p.name,
                        file_type="cad",
                        sheet_role=role,
                        page_range="Model",
                        summary=summary,
                        unit_scale_to_m=scale,
                    )
                )
            elif ext == ".pdf":
                page_count = 1
                summary = "ไฟล์ PDF แบบแปลน"
                try:
                    with PlanDocument(p) as doc:
                        page_count = doc.page_count
                        if page_count == 1:
                            scans = doc.scan_all_pages()
                            if scans and scans[0].detected_role != "unknown" and role_override is None:
                                role = scans[0].detected_role
                            summary = f"PDF 1 หน้า — {scans[0].title_snippet}" if scans else "PDF 1 หน้า"
                except Exception as exc:
                    summary = f"PDF ({exc})"

                if page_count > 1:
                    # Multi-page PDF: auto-scan every page and ask user to verify Plan/Section/Detail!
                    if self._classify_multipage_pdf(p):
                        continue
                    # If user canceled the wizard, still attach full range under chosen role
                    self.project.attached_plans.append(
                        PlanAttachment(
                            filepath=str(p),
                            filename=p.name,
                            file_type="pdf",
                            sheet_role=role,
                            page_range=f"1-{page_count}",
                            summary=f"PDF {page_count} หน้า (กด 'สแกน/เลือกหน้า PDF' เพื่อแยกหน้า Plan/Section/Detail)",
                        )
                    )
                else:
                    self.project.attached_plans.append(
                        PlanAttachment(
                            filepath=str(p),
                            filename=p.name,
                            file_type="pdf",
                            sheet_role=role,
                            page_range="1",
                            summary=summary,
                        )
                    )
            elif ext in PlanDocument.SUPPORTED_IMAGE_EXTS:
                self.project.attached_plans.append(
                    PlanAttachment(
                        filepath=str(p),
                        filename=p.name,
                        file_type="image",
                        sheet_role=role,
                        page_range="1",
                        summary="รูปภาพแบบแปลน (พร้อมวัดระยะ/พื้นที่)",
                    )
                )
            else:
                QMessageBox.warning(
                    self, "ไม่รองรับชนิดไฟล์", f"ไฟล์ {p.name} ไม่ใช่ PDF / รูปภาพ / DXF / DWG"
                )
        self.refresh()
        self.data_changed.emit()

    def _remove_selected_plan(self) -> None:
        row = self.plan_table.currentRow()
        if 0 <= row < len(self.project.attached_plans):
            self.project.attached_plans.pop(row)
            self.refresh()
            self.data_changed.emit()

    def _on_start_clicked(self) -> None:
        has_plans = len(self.project.attached_plans) > 0
        has_existing = any([
            self.project.footings,
            self.project.columns,
            self.project.beams,
            self.project.slabs,
            self.project.stairs,
            self.project.steel_roofs,
        ])
        if not has_plans and not has_existing:
            reply = QMessageBox.question(
                self,
                "ยังไม่ได้แนบไฟล์แบบก่อสร้าง",
                "คุณยังไม่ได้แนบไฟล์แบบ Plan / Section / Detail\n"
                "ต้องการเข้าสู่หน้าถอดแบบเพื่อกรอกข้อมูลเองเลยหรือไม่?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        # If a real multi-page PDF is attached and NO Detail page was assigned yet, ask the user!
        has_detail = any(a.sheet_role == "detail" for a in self.project.attached_plans)
        if not has_detail:
            real_pdfs = [
                Path(a.filepath)
                for a in self.project.attached_plans
                if a.file_type == "pdf" and a.filepath and Path(a.filepath).exists()
            ]
            if real_pdfs:
                try:
                    with PlanDocument(real_pdfs[0]) as doc:
                        is_multi = doc.page_count > 1
                except Exception:
                    is_multi = False
                if is_multi:
                    reply = QMessageBox.question(
                        self,
                        "ยังไม่ได้ระบุหน้าแบบขยาย (Detail)",
                        f"ไฟล์ '{real_pdfs[0].name}' มีหลายหน้า แต่ยังไม่ได้ระบุว่าจะใช้หน้าแบบขยาย (Detail) ที่หน้าไหน\n\n"
                        "ต้องการเปิดหน้าต่างดูตัวอย่างและเลือกหน้า Detail ตอนนี้หรือไม่?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    )
                    if reply == QMessageBox.StandardButton.Yes:
                        self._classify_multipage_pdf(
                            real_pdfs[0],
                            prompt_reason="กรุณาระบุว่าจะใช้หน้าแบบขยาย (Detail) ที่หน้าไหน (พร้อมตรวจสอบหน้า Plan และ Section)",
                        )

        self.project.enabled_categories = [
            key for key, chk in self._cat_checks if chk.isChecked()
        ]
        self.project.info.concrete_grade = self.cb_grade.currentText().strip() or "240 ksc (Cube)"
        self.project.takeoff_command = self.ed_command.toPlainText().strip()
        if self.project.takeoff_command:
            self.project.info.notes = self.project.takeoff_command

        self.start_takeoff_requested.emit(self._demo_mode)
