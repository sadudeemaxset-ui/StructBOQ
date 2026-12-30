"""Visual Multi-Page PDF Auto-Classifier & Page Picker Dialog (Plan / Section / Detail)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.models import PlanAttachment
from ..importers.plan_loader import PdfPageScan, PlanDocument, format_page_ranges


_PAGE_ROLE_CHOICES = [
    ("plan", "📐 Plan (แบบแปลน)"),
    ("section", "📏 Section (รูปตัด)"),
    ("detail", "🔍 Detail (แบบขยาย)"),
    ("skip", "⏭ ไม่ใช้หน้านี้"),
]


class PdfPageClassifierDialog(QDialog):
    """Scans all pages of a multi-page PDF, auto-detects Plan/Section/Detail,
    shows live page thumbnails, and asks the user to confirm or choose Detail pages."""

    def __init__(
        self,
        pdf_path: str | Path,
        initial_assignments: Optional[Dict[int, str]] = None,
        prompt_reason: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.pdf_path = Path(pdf_path)
        self.setWindowTitle(f"สแกนและเลือกหน้า PDF (Plan / Section / Detail) — {self.pdf_path.name}")
        self.resize(1040, 660)

        self._doc = PlanDocument(self.pdf_path)
        self._scans: List[PdfPageScan] = self._doc.scan_all_pages()
        self._role_combos: List[QComboBox] = []
        self._preview_cache: Dict[int, QPixmap] = {}

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # Auto-detection summary banner
        n_plan = sum(1 for s in self._scans if s.detected_role == "plan")
        n_sec = sum(1 for s in self._scans if s.detected_role == "section")
        n_det = sum(1 for s in self._scans if s.detected_role == "detail")
        n_unk = sum(1 for s in self._scans if s.detected_role == "unknown")

        banner = QFrame()
        if prompt_reason:
            banner.setStyleSheet(
                "background: #fef3c7; border: 1px solid #f59e0b; border-radius: 7px;"
            )
            b_text = f"⚠️ <b>{prompt_reason}</b>"
            b_color = "#92400e"
        elif n_det == 0 or n_unk > 0:
            banner.setStyleSheet(
                "background: #fef3c7; border: 1px solid #f59e0b; border-radius: 7px;"
            )
            b_text = (
                f"⚠️ <b>พบไฟล์ PDF ทั้งหมด {self._doc.page_count} หน้า</b> "
                f"(ตรวจพบอัตโนมัติ: Plan {n_plan}, Section {n_sec}, Detail {n_det}, ยังไม่ระบุ {n_unk} หน้า)<br>"
                "กรุณาคลิกดูภาพตัวอย่างแต่ละหน้าด้านขวา แล้วระบุว่าหน้าไหนเป็น <b>Plan</b>, <b>Section</b> และให้ใช้ <b>Detail (แบบขยาย)</b> ที่หน้าไหน"
            )
            b_color = "#92400e"
        else:
            banner.setStyleSheet(
                "background: #ecfdf5; border: 1px solid #10b981; border-radius: 7px;"
            )
            b_text = (
                f"✅ <b>สแกนไฟล์ PDF ทั้งหมด {self._doc.page_count} หน้าเรียบร้อย</b> — "
                f"ตรวจพบอัตโนมัติ: Plan {n_plan} หน้า | Section {n_sec} หน้า | Detail {n_det} หน้า<br>"
                "สามารถคลิกดูตัวอย่างแต่ละหน้าเพื่อตรวจสอบ หรือเปลี่ยนประเภทหน้าได้ตามต้องการก่อนยืนยัน"
            )
            b_color = "#065f46"

        blay = QVBoxLayout(banner)
        blay.setContentsMargins(12, 8, 12, 8)
        lbl_b = QLabel(b_text)
        lbl_b.setWordWrap(True)
        lbl_b.setStyleSheet(f"color: {b_color}; background: transparent;")
        blay.addWidget(lbl_b)
        root.addWidget(banner)

        # Quick helper buttons
        qrow = QHBoxLayout()
        btn_auto = QPushButton("🔍 สแกนแยกประเภทอัตโนมัติใหม่")
        btn_auto.setProperty("variant", "secondary")
        btn_unk_plan = QPushButton("ตั้งหน้าที่ยังไม่รู้ทั้งหมดเป็น Plan")
        btn_unk_plan.setProperty("variant", "secondary")
        btn_mark_det = QPushButton("📌 ตั้งหน้านี้เป็น Detail (แบบขยาย)")
        btn_mark_det.setProperty("variant", "accent")
        qrow.addWidget(btn_auto)
        qrow.addWidget(btn_unk_plan)
        qrow.addStretch()
        qrow.addWidget(btn_mark_det)
        root.addLayout(qrow)

        # Splitter: Left Page List Table | Right Live Page Preview
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.table = QTableWidget(len(self._scans), 3)
        self.table.setHorizontalHeaderLabels([
            "หน้า",
            "ชื่อแผ่น / ข้อความที่สแกนพบ",
            "กำหนดเป็นประเภท",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)

        for row, sc in enumerate(self._scans):
            it_pg = QTableWidgetItem(f"หน้า {sc.page_num}")
            it_pg.setFlags(it_pg.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_pg.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            kw_txt = f" [{', '.join(sc.matched_keywords)}]" if sc.matched_keywords else ""
            it_title = QTableWidgetItem(f"{sc.title_snippet}{kw_txt}")
            it_title.setFlags(it_title.flags() & ~Qt.ItemFlag.ItemIsEditable)

            cb = QComboBox()
            for rkey, rlbl in _PAGE_ROLE_CHOICES:
                cb.addItem(rlbl, rkey)

            # Determine initial role
            init_role = (initial_assignments or {}).get(sc.page_num)
            if not init_role:
                init_role = sc.detected_role if sc.detected_role != "unknown" else "plan"
            idx = next((i for i, (k, _) in enumerate(_PAGE_ROLE_CHOICES) if k == init_role), 0)
            cb.setCurrentIndex(idx)
            self._role_combos.append(cb)

            self.table.setItem(row, 0, it_pg)
            self.table.setItem(row, 1, it_title)
            self.table.setCellWidget(row, 2, cb)
            self.table.setRowHeight(row, 34)

        splitter.addWidget(self.table)

        # Right preview panel
        prev_box = QWidget()
        play = QVBoxLayout(prev_box)
        play.setContentsMargins(6, 0, 0, 0)
        self.lbl_prev_hdr = QLabel("<b>ตัวอย่างหน้าแบบแปลน (คลิกแถวซ้ายเพื่อเปลี่ยนหน้า)</b>")
        play.addWidget(self.lbl_prev_hdr)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.lbl_img = QLabel("กำลังโหลดตัวอย่าง...")
        self.lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_img.setStyleSheet("background: #ffffff; padding: 8px;")
        self.scroll.setWidget(self.lbl_img)
        play.addWidget(self.scroll, stretch=1)

        nav_row = QHBoxLayout()
        self.btn_prev_pg = QPushButton("◀ หน้าก่อน")
        self.btn_prev_pg.setProperty("variant", "secondary")
        self.btn_next_pg = QPushButton("หน้าถัดไป ▶")
        self.btn_next_pg.setProperty("variant", "secondary")
        nav_row.addWidget(self.btn_prev_pg)
        nav_row.addStretch()
        nav_row.addWidget(self.btn_next_pg)
        play.addLayout(nav_row)

        splitter.addWidget(prev_box)
        splitter.setSizes([520, 480])
        root.addWidget(splitter, stretch=1)

        # Summary & OK/Cancel
        self.lbl_summary = QLabel("")
        self.lbl_summary.setProperty("role", "summary-bar")
        root.addWidget(self.lbl_summary)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("✅ ยืนยันการแบ่งหน้า (Plan / Section / Detail)")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("ยกเลิก")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        # Signals
        self.table.currentCellChanged.connect(self._on_row_changed)
        for cb in self._role_combos:
            cb.currentIndexChanged.connect(self._update_summary)
        btn_auto.clicked.connect(self._reapply_auto)
        btn_unk_plan.clicked.connect(self._set_unknown_to_plan)
        btn_mark_det.clicked.connect(self._mark_current_as_detail)
        self.btn_prev_pg.clicked.connect(lambda: self._step_row(-1))
        self.btn_next_pg.clicked.connect(lambda: self._step_row(1))

        self._update_summary()
        if self._scans:
            self.table.selectRow(0)
            self._show_preview(0)

    def _step_row(self, delta: int) -> None:
        cur = max(0, self.table.currentRow())
        nxt = max(0, min(len(self._scans) - 1, cur + delta))
        self.table.selectRow(nxt)

    def _on_row_changed(self, row: int, _col: int, _pr: int, _pc: int) -> None:
        if 0 <= row < len(self._scans):
            self._show_preview(row)

    def _show_preview(self, row: int) -> None:
        sc = self._scans[row]
        self.lbl_prev_hdr.setText(
            f"<b>ตัวอย่างหน้า {sc.page_num} / {self._doc.page_count}</b> — {sc.title_snippet}"
        )
        pix = self._preview_cache.get(row)
        if pix is None:
            try:
                rendered = self._doc.render_page(row, dpi=96)
                pix = QPixmap()
                pix.loadFromData(rendered.png_bytes)
                self._preview_cache[row] = pix
            except Exception as exc:
                self.lbl_img.setText(f"แสดงตัวอย่างไม่ได้: {exc}")
                return
        scaled = pix.scaledToWidth(440, Qt.TransformationMode.SmoothTransformation)
        self.lbl_img.setPixmap(scaled)

    def _reapply_auto(self) -> None:
        for row, sc in enumerate(self._scans):
            role = sc.detected_role if sc.detected_role != "unknown" else "plan"
            idx = next((i for i, (k, _) in enumerate(_PAGE_ROLE_CHOICES) if k == role), 0)
            self._role_combos[row].setCurrentIndex(idx)
        self._update_summary()

    def _set_unknown_to_plan(self) -> None:
        for row, sc in enumerate(self._scans):
            if sc.detected_role == "unknown":
                self._role_combos[row].setCurrentIndex(0)
        self._update_summary()

    def _mark_current_as_detail(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._role_combos):
            self._role_combos[row].setCurrentIndex(2)  # detail
            self._update_summary()

    def _pages_by_role(self) -> Dict[str, List[int]]:
        by_role: Dict[str, List[int]] = {"plan": [], "section": [], "detail": []}
        for row, cb in enumerate(self._role_combos):
            r = cb.currentData()
            if r in by_role:
                by_role[r].append(row + 1)
        return by_role

    def _update_summary(self) -> None:
        by_role = self._pages_by_role()
        p_txt = format_page_ranges(by_role["plan"]) or "-"
        s_txt = format_page_ranges(by_role["section"]) or "-"
        d_txt = format_page_ranges(by_role["detail"]) or "ยังไม่ได้เลือก!"
        self.lbl_summary.setText(
            f"สรุปการแบ่งหน้า PDF ({self._doc.page_count} หน้า):   "
            f"📐 Plan: หน้า {p_txt}   |   📏 Section: หน้า {s_txt}   |   🔍 Detail: หน้า {d_txt}"
        )

    def get_role_attachments(self) -> List[PlanAttachment]:
        """Build grouped PlanAttachment items (one per non-empty role) for this PDF."""
        by_role = self._pages_by_role()
        role_titles = {"plan": "Plan", "section": "Section", "detail": "Detail"}
        attachments: List[PlanAttachment] = []
        for role in ("plan", "section", "detail"):
            pages = by_role[role]
            if not pages:
                continue
            prange = format_page_ranges(pages)
            snippets = [
                self._scans[p - 1].title_snippet
                for p in pages[:2]
                if self._scans[p - 1].has_text and self._scans[p - 1].title_snippet
            ]
            desc = f"{role_titles[role]}: PDF หน้า {prange} (จากทั้งหมด {self._doc.page_count} หน้า)"
            if snippets:
                desc += f" — {', '.join(snippets)}"
            attachments.append(
                PlanAttachment(
                    filepath=str(self.pdf_path),
                    filename=self.pdf_path.name,
                    file_type="pdf",
                    sheet_role=role,
                    page_range=prange,
                    summary=desc,
                )
            )
        return attachments

    def closeEvent(self, event) -> None:  # noqa: N802
        self._doc.close()
        super().closeEvent(event)

    def done(self, r: int) -> None:
        self._doc.close()
        super().done(r)
