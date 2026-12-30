"""Main Window for StructBOQ Desktop Application — 3-Stage Workflow.

Stage 1: ใส่แบบ & สั่งถอดแบบ (Plan/Section/Detail assignment + Takeoff Command)
Stage 2: ถอดแบบโครงสร้าง (Sub-pages: Plan, Section, Detail, and 5 Structural Categories)
Stage 3: ประเมินราคา BOQ (Pricing Command, editable rates, Rebar/Steel schedules, Export)
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..core.models import Project
from ..core.storage import create_sample_project, load_project, save_project
from ..core.updater import UpdateInfo, load_updater_config
from ..exporters.excel_exporter import export_boq_to_excel
from ..exporters.pdf_exporter import export_boq_to_pdf
from ..importers.cad_importer import auto_map_cad_layers_to_project, import_cad_file
from .boq_view import BOQDashboardTab
from .cad_dialog import CADImportDialog
from .settings_dialog import SettingsDialog
from .start_workflow import StartWorkflowTab
from .takeoff_workspace import TakeoffWorkspaceTab
from .update_dialog import UpdateCheckWorker, UpdateDialog


class MainWindow(QMainWindow):
    """Top-level desktop window organizing the 3-stage Takeoff -> Pricing workflow."""

    def __init__(self, initial_project: Optional[Project] = None) -> None:
        super().__init__()
        self.project: Project = initial_project or Project()
        self._current_file: Optional[Path] = None
        self._dirty: bool = False
        self._pending_update: Optional[UpdateInfo] = None
        self._bg_update_worker: Optional[UpdateCheckWorker] = None

        self.resize(1380, 860)
        self._build_menus_and_toolbar()
        self._build_central_ui()
        self._sync_project_info_bar()
        self._update_window_title()

        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage(
            "ขั้นตอนที่ 1: แนบแบบก่อสร้าง (ระบุหน้า Plan / Section / Detail) แล้วสั่งเริ่มถอดแบบ"
        )
        # Quiet non-blocking background check for new version after startup
        QTimer.singleShot(2500, self._start_background_update_check)

    def _build_menus_and_toolbar(self) -> None:
        self.act_new = QAction("โปรเจคใหม่", self)
        self.act_new.setShortcut("Ctrl+N")
        self.act_open = QAction("เปิดโปรเจค (.stq)", self)
        self.act_open.setShortcut("Ctrl+O")
        self.act_save = QAction("บันทึก", self)
        self.act_save.setShortcut("Ctrl+S")
        self.act_save_as = QAction("บันทึกเป็น...", self)
        self.act_sample = QAction("โหลดบ้านตัวอย่าง 2 ชั้น", self)
        self.act_cad = QAction("นำเข้า CAD (.DXF/.DWG)", self)
        self.act_excel = QAction("ส่งออก Excel (.xlsx)", self)
        self.act_pdf = QAction("ส่งออกรายงาน PDF", self)
        self.act_settings = QAction("ตั้งค่าเหล็ก/ส่วนเผื่อ/ราคา", self)
        self.act_update = QAction("🔄 ตรวจสอบอัปเดต", self)
        self.act_about = QAction("เกี่ยวกับโปรแกรม", self)

        self.act_new.triggered.connect(self._on_new_project)
        self.act_open.triggered.connect(self._on_open_project)
        self.act_save.triggered.connect(self._on_save_project)
        self.act_save_as.triggered.connect(self._on_save_as_project)
        self.act_sample.triggered.connect(self._on_load_sample)
        self.act_cad.triggered.connect(self._on_import_cad)
        self.act_excel.triggered.connect(self._on_export_excel)
        self.act_pdf.triggered.connect(self._on_export_pdf)
        self.act_settings.triggered.connect(self._on_open_settings)
        self.act_update.triggered.connect(self._on_check_update)
        self.act_about.triggered.connect(self._on_about)

        mb = self.menuBar()
        m_file = mb.addMenu("ไฟล์ (File)")
        m_file.addAction(self.act_new)
        m_file.addAction(self.act_open)
        m_file.addAction(self.act_save)
        m_file.addAction(self.act_save_as)
        m_file.addSeparator()
        m_file.addAction(self.act_sample)

        m_tools = mb.addMenu("เครื่องมือ (Tools)")
        m_tools.addAction(self.act_cad)
        m_tools.addAction(self.act_settings)

        m_export = mb.addMenu("ส่งออกรายงาน (Export)")
        m_export.addAction(self.act_excel)
        m_export.addAction(self.act_pdf)

        m_help = mb.addMenu("ช่วยเหลือ (Help)")
        m_help.addAction(self.act_update)
        m_help.addSeparator()
        m_help.addAction(self.act_about)

        tb = QToolBar("Main Toolbar", self)
        tb.setMovable(False)
        tb.addAction(self.act_new)
        tb.addAction(self.act_open)
        tb.addAction(self.act_save)
        tb.addSeparator()
        tb.addAction(self.act_cad)
        tb.addAction(self.act_settings)
        tb.addSeparator()
        tb.addAction(self.act_excel)
        tb.addAction(self.act_pdf)
        tb.addSeparator()
        tb.addAction(self.act_update)
        self.addToolBar(tb)

    def _build_central_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        # Hidden-by-default Auto-Update Notification Banner
        self.update_banner = QFrame()
        self.update_banner.setVisible(False)
        self.update_banner.setStyleSheet(
            "background: #ecfdf5; border: 1px solid #10b981; border-radius: 6px;"
        )
        ub_lay = QHBoxLayout(self.update_banner)
        ub_lay.setContentsMargins(10, 6, 10, 6)
        self.lbl_update_banner = QLabel("")
        self.lbl_update_banner.setStyleSheet("color: #065f46; font-weight: bold; border: none;")
        btn_upd_now = QPushButton("⬇ อัปเดตทันที (ไม่ต้องลงใหม่)")
        btn_upd_now.setProperty("variant", "accent")
        btn_upd_hide = QPushButton("ไว้ทีหลัง")
        btn_upd_hide.setProperty("variant", "secondary")
        btn_upd_now.clicked.connect(self._on_check_update)
        btn_upd_hide.clicked.connect(lambda: self.update_banner.setVisible(False))
        ub_lay.addWidget(self.lbl_update_banner, stretch=1)
        ub_lay.addWidget(btn_upd_now)
        ub_lay.addWidget(btn_upd_hide)
        root.addWidget(self.update_banner)

        # Project Info Strip
        info_frame = QFrame()
        info_frame.setStyleSheet(
            "background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        info_lay = QHBoxLayout(info_frame)
        info_lay.setContentsMargins(10, 6, 10, 6)
        info_lay.setSpacing(8)

        self.ed_proj_name = QLineEdit()
        self.ed_proj_name.setPlaceholderText("ชื่อโครงการ")
        self.ed_owner = QLineEdit()
        self.ed_owner.setPlaceholderText("เจ้าของโครงการ")
        self.ed_location = QLineEdit()
        self.ed_location.setPlaceholderText("สถานที่ก่อสร้าง")
        self.ed_estimator = QLineEdit()
        self.ed_estimator.setPlaceholderText("ผู้ถอดแบบ/ประมาณราคา")
        self.ed_grade = QLineEdit()
        self.ed_grade.setPlaceholderText("กำลังอัดคอนกรีต เช่น 240 ksc")

        info_lay.addWidget(QLabel("<b>โครงการ:</b>"))
        info_lay.addWidget(self.ed_proj_name, stretch=2)
        info_lay.addWidget(QLabel("เจ้าของ:"))
        info_lay.addWidget(self.ed_owner, stretch=1)
        info_lay.addWidget(QLabel("สถานที่:"))
        info_lay.addWidget(self.ed_location, stretch=1)
        info_lay.addWidget(QLabel("ผู้ถอดแบบ:"))
        info_lay.addWidget(self.ed_estimator, stretch=1)
        info_lay.addWidget(QLabel("คอนกรีต:"))
        info_lay.addWidget(self.ed_grade, stretch=1)
        root.addWidget(info_frame)

        for ed in (
            self.ed_proj_name,
            self.ed_owner,
            self.ed_location,
            self.ed_estimator,
            self.ed_grade,
        ):
            ed.editingFinished.connect(self._on_project_info_edited)

        # 3-Stage Primary Tabs: Takeoff Command -> Takeoff (Plan/Section/Detail) -> Pricing BOQ
        self.tabs = QTabWidget()
        self.start_tab = StartWorkflowTab(self.project)
        self.takeoff_tab = TakeoffWorkspaceTab(self.project)
        self.boq_tab = BOQDashboardTab(self.project)

        self.tabs.addTab(self.start_tab, "🚀 1. ใส่แบบ & สั่งถอดแบบ")
        self.tabs.addTab(self.takeoff_tab, "📐 2. ถอดแบบ (Plan / Section / Detail)")
        self.tabs.addTab(self.boq_tab, "💰 3. ประเมินราคา BOQ")
        root.addWidget(self.tabs, stretch=1)

        # Wire workflow transitions
        self.start_tab.start_takeoff_requested.connect(self._on_start_takeoff)
        self.start_tab.data_changed.connect(self._mark_dirty)
        self.takeoff_tab.data_changed.connect(self._on_takeoff_data_changed)
        self.takeoff_tab.proceed_to_pricing_requested.connect(self._on_proceed_to_pricing)
        self.boq_tab.data_changed.connect(self._mark_dirty)
        self.boq_tab.export_excel_requested.connect(self._on_export_excel)
        self.boq_tab.export_pdf_requested.connect(self._on_export_pdf)

        self.setCentralWidget(central)

    def _on_start_takeoff(self, use_demo: bool) -> None:
        """Stage 1 -> Stage 2: Execute Takeoff command and open Plan/Section/Detail workspace."""
        enabled = set(self.project.enabled_categories)
        logs = []

        if use_demo:
            sample = create_sample_project()
            if self.project.info.name.startswith("โครงการใหม่"):
                self.project.info.name = sample.info.name
                self.project.info.owner = sample.info.owner
                self.project.info.location = sample.info.location
                self.project.info.estimator = sample.info.estimator
            self.project.footings = sample.footings if "footing" in enabled else []
            self.project.columns = sample.columns if "column" in enabled else []
            self.project.beams = sample.beams if "beam" in enabled else []
            self.project.slabs = sample.slabs if "slab_stair" in enabled else []
            self.project.stairs = sample.stairs if "slab_stair" in enabled else []
            self.project.steel_roofs = sample.steel_roofs if "steel_roof" in enabled else []
            logs.append("ถอดแบบโครงสร้างตัวอย่าง 2 ชั้น")
        else:
            for plan in self.project.attached_plans:
                if plan.file_type == "cad" and plan.filepath:
                    try:
                        cad_res = import_cad_file(
                            plan.filepath, unit_scale_override=plan.unit_scale_to_m
                        )
                        mapped = auto_map_cad_layers_to_project(
                            cad_res, self.project, enabled_categories=list(enabled)
                        )
                        logs.extend(mapped)
                    except Exception as exc:
                        QMessageBox.warning(
                            self, "อ่านไฟล์ CAD ไม่สำเร็จ", f"{plan.filename}: {exc}"
                        )

        self.project.is_takeoff_started = True
        self._reload_all_tabs()
        self.takeoff_tab.load_initial_sheets()
        self._mark_dirty()

        # Move to Stage 2: Takeoff Workspace (NOT Pricing yet!)
        self.tabs.setCurrentWidget(self.takeoff_tab)
        msg = "เริ่มถอดแบบเรียบร้อย — ตรวจสอบหน้า Plan / Section / Detail และตาราง 5 หมวด ก่อนกดไปหน้าประเมินราคา BOQ"
        if logs:
            msg = f"ถอดแบบเบื้องต้นแล้ว ({', '.join(logs[:3])}) — ตรวจสอบหน้า Plan / Section / Detail ก่อนไปหน้าประเมินราคา"
        self.statusBar().showMessage(msg)

    def _on_proceed_to_pricing(self) -> None:
        """Stage 2 -> Stage 3: Move from Takeoff workspace to BOQ Pricing page."""
        self.boq_tab.refresh()
        self.tabs.setCurrentWidget(self.boq_tab)
        self.statusBar().showMessage(
            "ขั้นตอนที่ 3: ระบุคำสั่งประเมินราคา ปรับค่าวัสดุ/ค่าแรง Overhead & VAT แล้วส่งออก Excel/PDF"
        )

    def _sync_project_info_bar(self) -> None:
        info = self.project.info
        self.ed_proj_name.setText(info.name)
        self.ed_owner.setText(info.owner)
        self.ed_location.setText(info.location)
        self.ed_estimator.setText(info.estimator)
        self.ed_grade.setText(info.concrete_grade)

    def _on_project_info_edited(self) -> None:
        info = self.project.info
        info.name = self.ed_proj_name.text().strip() or "โครงการใหม่"
        info.owner = self.ed_owner.text().strip()
        info.location = self.ed_location.text().strip()
        info.estimator = self.ed_estimator.text().strip()
        info.concrete_grade = self.ed_grade.text().strip() or "240 ksc (Cube)"
        self.takeoff_tab.refresh()
        self.boq_tab.refresh()
        self._mark_dirty()

    def _reload_all_tabs(self) -> None:
        self._sync_project_info_bar()
        self.start_tab.set_project(self.project)
        self.takeoff_tab.set_project(self.project)
        self.boq_tab.set_project(self.project)

    def _on_takeoff_data_changed(self) -> None:
        self.project.is_takeoff_started = True
        self.boq_tab.refresh()
        self._mark_dirty()

    def _mark_dirty(self) -> None:
        self._dirty = True
        self._update_window_title()

    def _update_window_title(self) -> None:
        fname = self._current_file.name if self._current_file else "ยังไม่ได้บันทึก"
        star = " *" if self._dirty else ""
        self.setWindowTitle(
            f"{__app_name__} v{__version__} — {self.project.info.name} [{fname}]{star}"
        )

    def _confirm_discard_if_dirty(self) -> bool:
        if not self._dirty:
            return True
        reply = QMessageBox.question(
            self,
            "ยังไม่ได้บันทึกโปรเจค",
            "มีการแก้ไขที่ยังไม่ได้บันทึก ต้องการดำเนินการต่อโดยไม่บันทึกหรือไม่?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    # --- File actions ---
    def _on_new_project(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        self.project = Project()
        self._current_file = None
        self._dirty = False
        self._reload_all_tabs()
        self.tabs.setCurrentWidget(self.start_tab)
        self._update_window_title()
        self.statusBar().showMessage("สร้างโปรเจคใหม่ — แนบแบบก่อสร้าง (Plan/Section/Detail) แล้วสั่งถอดแบบ")

    def _on_load_sample(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        self.project = create_sample_project()
        self._current_file = None
        self._dirty = False
        self._reload_all_tabs()
        self.tabs.setCurrentWidget(self.takeoff_tab)
        self._update_window_title()
        self.statusBar().showMessage("โหลดโปรเจคตัวอย่างบ้าน คสล. 2 ชั้น เรียบร้อยแล้ว")

    def _on_open_project(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "เปิดไฟล์โปรเจค StructBOQ", "", "StructBOQ Project (*.stq);;All Files (*)"
        )
        if not path:
            return
        try:
            self.project = load_project(path)
            self._current_file = Path(path)
            self._dirty = False
            self._reload_all_tabs()
            self._update_window_title()
            self.statusBar().showMessage(f"เปิดโปรเจค: {path}")
        except Exception as exc:
            QMessageBox.critical(self, "เปิดโปรเจคไม่สำเร็จ", str(exc))

    def _on_save_project(self) -> None:
        if self._current_file is None:
            self._on_save_as_project()
            return
        try:
            self._current_file = save_project(self.project, self._current_file)
            self._dirty = False
            self._update_window_title()
            self.statusBar().showMessage(f"บันทึกโปรเจคแล้ว: {self._current_file}")
        except Exception as exc:
            QMessageBox.critical(self, "บันทึกไม่สำเร็จ", str(exc))

    def _on_save_as_project(self) -> None:
        default_name = f"{self.project.info.name}.stq"
        path, _ = QFileDialog.getSaveFileName(
            self, "บันทึกไฟล์โปรเจค", default_name, "StructBOQ Project (*.stq)"
        )
        if not path:
            return
        self._current_file = Path(path)
        self._on_save_project()

    # --- Tools & Exports ---
    def _on_import_cad(self) -> None:
        dlg = CADImportDialog(self.project, self)
        dlg.exec()
        if dlg.imported_count > 0:
            self.project.is_takeoff_started = True
            self.takeoff_tab.refresh()
            self.boq_tab.refresh()
            self._mark_dirty()
            self.statusBar().showMessage(f"นำเข้าข้อมูลจากไฟล์ CAD จำนวน {dlg.imported_count} รายการ")

    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(self.project.settings, self)
        if dlg.exec():
            self.takeoff_tab.refresh()
            self.boq_tab.refresh()
            self._mark_dirty()
            self.statusBar().showMessage("บันทึกการตั้งค่ามาตรฐานและส่วนเผื่อเรียบร้อยแล้ว")

    def _on_export_excel(self) -> None:
        default_name = f"BOQ_{self.project.info.name}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "ส่งออกตาราง BOQ เป็น Excel", default_name, "Excel Workbook (*.xlsx)"
        )
        if not path:
            return
        try:
            out = export_boq_to_excel(self.project, self.boq_tab.summary, path)
            QMessageBox.information(
                self, "ส่งออก Excel สำเร็จ", f"บันทึกไฟล์ Excel เรียบร้อยแล้ว:\n{out}"
            )
            self.statusBar().showMessage(f"ส่งออก Excel แล้ว: {out}")
        except Exception as exc:
            QMessageBox.critical(self, "ส่งออก Excel ไม่สำเร็จ", str(exc))

    def _on_export_pdf(self) -> None:
        default_name = f"BOQ_{self.project.info.name}.pdf"
        path, _ = QFileDialog.getSaveFileName(
            self, "ส่งออกรายงาน BOQ เป็น PDF", default_name, "PDF Document (*.pdf)"
        )
        if not path:
            return
        try:
            out = export_boq_to_pdf(self.project, self.boq_tab.summary, path)
            QMessageBox.information(
                self, "ส่งออก PDF สำเร็จ", f"บันทึกรายงาน PDF เรียบร้อยแล้ว:\n{out}"
            )
            self.statusBar().showMessage(f"ส่งออก PDF แล้ว: {out}")
        except Exception as exc:
            QMessageBox.critical(self, "ส่งออก PDF ไม่สำเร็จ", str(exc))

    # --- Auto-Update ---
    def _start_background_update_check(self) -> None:
        cfg = load_updater_config()
        if not cfg.auto_check_on_startup:
            return
        self._bg_update_worker = UpdateCheckWorker(cfg, self)
        self._bg_update_worker.finished_info.connect(self._on_bg_update_found)
        # Silently ignore network errors on background check
        self._bg_update_worker.start()

    def _on_bg_update_found(self, info: UpdateInfo) -> None:
        if info.has_update:
            self._pending_update = info
            self.lbl_update_banner.setText(
                f"🎉 พบโปรแกรม StructBOQ เวอร์ชันใหม่ v{info.latest_version} (ปัจจุบัน v{info.current_version}) — อัปเดตทับได้ทันทีโดยไม่ต้องลงใหม่"
            )
            self.update_banner.setVisible(True)
            self.statusBar().showMessage(f"พบเวอร์ชันใหม่ v{info.latest_version} พร้อมอัปเดต")

    def _on_check_update(self) -> None:
        dlg = UpdateDialog(initial_info=self._pending_update, parent=self)
        dlg.exec()

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            f"เกี่ยวกับ {__app_name__}",
            f"<b>{__app_name__} v{__version__}</b><br><br>"
            "โปรแกรมถอดแบบโครงสร้างและประมาณราคา BOQ บนคอมพิวเตอร์ (Python + PySide6)<br>"
            "• ขั้นที่ 1: แนบแบบก่อสร้าง ระบุหน้า Plan / Section / Detail และออกคำสั่งถอดแบบ<br>"
            "• ขั้นที่ 2: ถอดแบบแยกหน้าย่อย Plan / Section / Detail, เหล็ก 3 มิติ และแผนตัดเหล็ก 10 ม.<br>"
            "• ขั้นที่ 3: ประเมินราคา BOQ แยกค่าวัสดุ-ค่าแรง และส่งออก Excel (.xlsx) / PDF<br>"
            "• รองรับการตรวจสอบและอัปเดตเวอร์ชันใหม่อัตโนมัติในตัวโปรแกรม (ไม่ต้องลงใหม่)",
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._confirm_discard_if_dirty():
            event.accept()
        else:
            event.ignore()
