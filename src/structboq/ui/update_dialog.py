"""Auto-Update Dialog & Background Check Workers for StructBOQ."""

from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Optional

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from .. import __version__
from ..core.updater import (
    UpdateInfo,
    UpdaterConfig,
    check_for_update,
    download_update_file,
    is_frozen_windows_exe,
    launch_windows_self_update,
    load_updater_config,
    save_updater_config,
)


class UpdateCheckWorker(QThread):
    """Non-blocking thread that checks for a newer StructBOQ release."""

    finished_info = Signal(object)  # UpdateInfo
    failed = Signal(str)

    def __init__(self, config: Optional[UpdaterConfig] = None, parent=None) -> None:
        super().__init__(parent)
        self.config = config

    def run(self) -> None:
        try:
            info = check_for_update(current_version=__version__, config=self.config)
            self.finished_info.emit(info)
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateDownloadWorker(QThread):
    """Non-blocking thread that downloads the new StructBOQ.exe with progress updates."""

    progress = Signal(int, int)  # downloaded_bytes, total_bytes
    finished_file = Signal(str)  # path to downloaded .exe
    failed = Signal(str)

    def __init__(self, info: UpdateInfo, config: UpdaterConfig, parent=None) -> None:
        super().__init__(parent)
        self.info = info
        self.config = config

    def run(self) -> None:
        try:
            if is_frozen_windows_exe():
                # Save alongside current .exe if writable, otherwise temp folder
                exe_dir = Path(self.info.asset_name)
                try:
                    import sys

                    target_dir = Path(sys.executable).resolve().parent
                    test_path = target_dir / f".structboq_write_test_{id(self)}"
                    test_path.write_text("ok", encoding="utf-8")
                    test_path.unlink()
                    dest = target_dir / f"StructBOQ_v{self.info.latest_version}_new.exe"
                except Exception:
                    dest = Path(tempfile.gettempdir()) / f"StructBOQ_v{self.info.latest_version}_new.exe"
            else:
                dest = Path(tempfile.gettempdir()) / f"StructBOQ_v{self.info.latest_version}.exe"

            out = download_update_file(
                self.info.download_url,
                dest,
                progress_cb=lambda done, total: self.progress.emit(done, total),
                token=self.config.github_token,
                verify_pe_exe=True,
            )
            self.finished_file.emit(str(out))
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateDialog(QDialog):
    """Interactive Thai Auto-Update Dialog (Check -> Download -> Replace & Restart)."""

    def __init__(self, initial_info: Optional[UpdateInfo] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ตรวจสอบและอัปเดตโปรแกรม StructBOQ")
        self.setMinimumWidth(560)
        self.config = load_updater_config()
        self._info: Optional[UpdateInfo] = initial_info
        self._check_worker: Optional[UpdateCheckWorker] = None
        self._dl_worker: Optional[UpdateDownloadWorker] = None

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # Status Header Card
        hdr = QFrame()
        hdr.setStyleSheet(
            "background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px;"
        )
        hlay = QVBoxLayout(hdr)
        hlay.setContentsMargins(12, 10, 12, 10)
        self.lbl_status = QLabel(f"<b>เวอร์ชันที่ติดตั้งอยู่ปัจจุบัน: v{__version__}</b>")
        self.lbl_status.setStyleSheet("font-size: 11pt; color: #1e3a5f; border: none;")
        self.lbl_detail = QLabel("กดปุ่ม 'ตรวจสอบอัปเดตเดี๋ยวนี้' เพื่อค้นหาเวอร์ชันใหม่ (อัปเดตทับได้โดยไม่ต้องลงใหม่)")
        self.lbl_detail.setWordWrap(True)
        self.lbl_detail.setStyleSheet("color: #475569; border: none;")
        hlay.addWidget(self.lbl_status)
        hlay.addWidget(self.lbl_detail)
        root.addWidget(hdr)

        # Release Notes
        root.addWidget(QLabel("<b>รายละเอียดการอัปเดต (Release Notes):</b>"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setReadOnly(True)
        self.txt_notes.setMinimumHeight(130)
        self.txt_notes.setPlaceholderText("ยังไม่มีข้อมูลการอัปเดต")
        root.addWidget(self.txt_notes)

        # Download Progress
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        # Action Buttons
        btn_row = QHBoxLayout()
        self.btn_check = QPushButton("🔍 ตรวจสอบอัปเดตเดี๋ยวนี้")
        self.btn_check.setProperty("variant", "secondary")
        self.btn_update = QPushButton("⬇ ดาวน์โหลดและอัปเดตอัตโนมัติ")
        self.btn_update.setProperty("variant", "accent")
        self.btn_update.setEnabled(False)
        self.btn_web = QPushButton("🌐 เปิดหน้าเว็บ Release")
        self.btn_web.setProperty("variant", "secondary")
        self.btn_web.setEnabled(False)
        self.btn_close = QPushButton("ปิด")

        btn_row.addWidget(self.btn_check)
        btn_row.addWidget(self.btn_update)
        btn_row.addWidget(self.btn_web)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_close)
        root.addLayout(btn_row)

        # Settings group (collapsible-style simple form)
        grp = QGroupBox("ตั้งค่าแหล่งอัปเดต (Update Source)")
        form = QFormLayout(grp)
        self.chk_auto = QCheckBox("ตรวจสอบเวอร์ชันใหม่อัตโนมัติทุกครั้งที่เปิดโปรแกรม")
        self.chk_auto.setChecked(self.config.auto_check_on_startup)
        self.ed_repo = QLineEdit(self.config.github_repo)
        self.ed_manifest = QLineEdit(self.config.custom_manifest_url)
        self.ed_manifest.setPlaceholderText("(ไม่บังคับ) URL ไฟล์ JSON สำหรับอัปเดตแบบกำหนดเอง")
        self.ed_token = QLineEdit(self.config.github_token)
        self.ed_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_token.setPlaceholderText("(ไม่บังคับ) ใส่เฉพาะกรณีใช้ GitHub Repository ส่วนตัว")

        self.btn_save_cfg = QPushButton("บันทึกการตั้งค่าอัปเดต")
        self.btn_save_cfg.setProperty("variant", "secondary")

        form.addRow("", self.chk_auto)
        form.addRow("GitHub Repository:", self.ed_repo)
        form.addRow("Custom Manifest URL:", self.ed_manifest)
        form.addRow("GitHub Token:", self.ed_token)
        form.addRow("", self.btn_save_cfg)
        root.addWidget(grp)

        # Signals
        self.btn_check.clicked.connect(self._on_check_clicked)
        self.btn_update.clicked.connect(self._on_download_and_apply)
        self.btn_web.clicked.connect(self._on_open_web)
        self.btn_save_cfg.clicked.connect(self._on_save_config)
        self.btn_close.clicked.connect(self.accept)

        if self._info is not None:
            self._display_info(self._info)
        else:
            self._on_check_clicked()

    def _read_ui_config(self) -> UpdaterConfig:
        return UpdaterConfig(
            github_repo=self.ed_repo.text().strip() or self.config.github_repo,
            custom_manifest_url=self.ed_manifest.text().strip(),
            github_token=self.ed_token.text().strip(),
            auto_check_on_startup=self.chk_auto.isChecked(),
        )

    def _on_save_config(self) -> None:
        self.config = self._read_ui_config()
        save_updater_config(self.config)
        QMessageBox.information(self, "บันทึกแล้ว", "บันทึกการตั้งค่าแหล่งอัปเดตเรียบร้อยแล้ว")

    def _on_check_clicked(self) -> None:
        self.config = self._read_ui_config()
        save_updater_config(self.config)
        self.btn_check.setEnabled(False)
        self.btn_update.setEnabled(False)
        self.lbl_detail.setText("กำลังเชื่อมต่อเซิร์ฟเวอร์เพื่อตรวจสอบเวอร์ชันล่าสุด...")

        self._check_worker = UpdateCheckWorker(self.config, self)
        self._check_worker.finished_info.connect(self._on_check_finished)
        self._check_worker.failed.connect(self._on_check_failed)
        self._check_worker.start()

    def _on_check_finished(self, info: UpdateInfo) -> None:
        self.btn_check.setEnabled(True)
        self._info = info
        self._display_info(info)

    def _on_check_failed(self, err: str) -> None:
        self.btn_check.setEnabled(True)
        self.lbl_status.setText(f"<b>เวอร์ชันปัจจุบัน: v{__version__}</b>")
        self.lbl_detail.setText(f"⚠️ ไม่สามารถตรวจสอบอัปเดตได้: {err}")

    def _display_info(self, info: UpdateInfo) -> None:
        self.btn_web.setEnabled(bool(info.html_url))
        self.txt_notes.setPlainText(info.release_notes or "(ไม่มีรายละเอียดเพิ่มเติม)")
        if info.has_update:
            size_mb = f" ({info.asset_size_bytes / (1024 * 1024):.1f} MB)" if info.asset_size_bytes > 0 else ""
            self.lbl_status.setText(
                f"🎉 <b>พบเวอร์ชันใหม่: v{info.latest_version}</b> (ปัจจุบัน v{info.current_version})"
            )
            self.lbl_status.setStyleSheet("font-size: 11.5pt; color: #059669; border: none;")
            if info.download_url:
                self.lbl_detail.setText(
                    f"พร้อมดาวน์โหลดไฟล์ {info.asset_name}{size_mb} และอัปเดตทับตัวเดิมอัตโนมัติ (ข้อมูลโปรเจค .stq ไม่สูญหาย)"
                )
                self.btn_update.setEnabled(True)
            else:
                self.lbl_detail.setText(
                    "พบเวอร์ชันใหม่แต่ยังไม่มีไฟล์ .exe แนบใน Release — กด 'เปิดหน้าเว็บ Release' เพื่อดูรายละเอียด"
                )
                self.btn_update.setEnabled(False)
        else:
            self.lbl_status.setText(
                f"✅ <b>คุณใช้งานเวอร์ชันล่าสุดอยู่แล้ว (v{info.current_version})</b>"
            )
            self.lbl_status.setStyleSheet("font-size: 11pt; color: #1e3a5f; border: none;")
            self.lbl_detail.setText(f"เวอร์ชันล่าสุดบนเซิร์ฟเวอร์: v{info.latest_version}")
            self.btn_update.setEnabled(False)

    def _on_download_and_apply(self) -> None:
        if not self._info or not self._info.download_url:
            return
        self.btn_check.setEnabled(False)
        self.btn_update.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.lbl_detail.setText(f"กำลังดาวน์โหลด {self._info.asset_name} ...")

        self._dl_worker = UpdateDownloadWorker(self._info, self.config, self)
        self._dl_worker.progress.connect(self._on_dl_progress)
        self._dl_worker.finished_file.connect(self._on_dl_finished)
        self._dl_worker.failed.connect(self._on_dl_failed)
        self._dl_worker.start()

    def _on_dl_progress(self, done: int, total: int) -> None:
        if total > 0:
            pct = int((done / total) * 100)
            self.progress.setRange(0, 100)
            self.progress.setValue(min(100, pct))
            self.lbl_detail.setText(
                f"กำลังดาวน์โหลด... {done / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB ({pct}%)"
            )
        else:
            self.progress.setRange(0, 0)
            self.lbl_detail.setText(f"กำลังดาวน์โหลด... {done / (1024 * 1024):.1f} MB")

    def _on_dl_failed(self, err: str) -> None:
        self.btn_check.setEnabled(True)
        self.btn_update.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.critical(self, "ดาวน์โหลดอัปเดตไม่สำเร็จ", err)
        self.lbl_detail.setText(f"⚠️ ดาวน์โหลดไม่สำเร็จ: {err}")

    def _on_dl_finished(self, filepath: str) -> None:
        self.progress.setValue(100)
        new_exe = Path(filepath)
        if is_frozen_windows_exe():
            reply = QMessageBox.question(
                self,
                "พร้อมติดตั้งอัปเดต",
                f"ดาวน์โหลด StructBOQ v{self._info.latest_version if self._info else ''} เรียบร้อยแล้ว!\n\n"
                "โปรแกรมจะปิดตัวชั่วคราว อัปเดตไฟล์ทับตัวเดิม และเปิดขึ้นมาใหม่อัตโนมัติ\n"
                "(กรุณาตรวจสอบว่าบันทึกไฟล์โปรเจค .stq เรียบร้อยแล้ว)\n\n"
                "ต้องการอัปเดตและรีสตาร์ตตอนนี้เลยหรือไม่?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                launch_windows_self_update(new_exe)
                app = QApplication.instance()
                if app is not None:
                    app.quit()
                return
            self.lbl_detail.setText(f"ดาวน์โหลดไฟล์เก็บไว้ที่: {new_exe}")
            self.btn_update.setEnabled(True)
        else:
            QMessageBox.information(
                self,
                "ดาวน์โหลดไฟล์ใหม่แล้ว",
                f"ดาวน์โหลดไฟล์เวอร์ชันใหม่เรียบร้อยที่:\n{new_exe}\n\n"
                "(คุณกำลังรันจากซอร์สโค้ด Python — หากเปิดผ่านไฟล์ StructBOQ.exe ระบบจะอัปเดตทับและรีสตาร์ตให้อัตโนมัติ)",
            )
            self.btn_check.setEnabled(True)
            self.btn_update.setEnabled(True)

    def _on_open_web(self) -> None:
        if self._info and self._info.html_url:
            QDesktopServices.openUrl(QUrl(self._info.html_url))
