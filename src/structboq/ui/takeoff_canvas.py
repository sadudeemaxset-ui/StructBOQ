"""Interactive On-Screen Takeoff Canvas for PDF and Image structural plans.

Features:
- Open multi-page PDF (PyMuPDF) or raster images (PNG/JPG/BMP/TIFF)
- Zoom (wheel & buttons), Fit to view, Pan
- Scale calibration (click 2 known points -> enter distance in meters)
- Measure distance (multi-segment polyline)
- Measure area (closed polygon)
- Point counter (click to mark & count columns/footings/piles)
- Push any recorded measurement straight into a structural element (Beam/Slab/Column/Footing/Roof)
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap, QPolygonF, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QGraphicsEllipseItem,
    QGraphicsLineItem,
    QGraphicsPixmapItem,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    Project,
    SlabItem,
    SteelRoofItem,
    TakeoffMeasurement,
)
from ..importers.plan_loader import PlanDocument


def _polygon_area_px(pts: List[QPointF]) -> float:
    if len(pts) < 3:
        return 0.0
    area = 0.0
    n = len(pts)
    for i in range(n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        area += p1.x() * p2.y() - p2.x() * p1.y()
    return abs(area) * 0.5


class PlanGraphicsView(QGraphicsView):
    """Interactive graphics view supporting wheel zoom and click-based takeoff tools."""

    point_clicked = Signal(QPointF)
    finish_requested = Signal()

    def __init__(self, scene: QGraphicsScene, parent=None) -> None:
        super().__init__(scene, parent)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.mode: str = "pan"  # pan | calibrate | distance | area | count
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        if mode == "pan":
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.setCursor(Qt.CursorShape.CrossCursor)

    def wheelEvent(self, event: QWheelEvent) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
        self.scale(factor, factor)

    def mousePressEvent(self, event) -> None:
        if self.mode != "pan":
            if event.button() == Qt.MouseButton.LeftButton:
                pt = self.mapToScene(event.position().toPoint())
                self.point_clicked.emit(pt)
                return
            if event.button() == Qt.MouseButton.RightButton:
                self.finish_requested.emit()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if self.mode in ("distance", "area", "count"):
            self.finish_requested.emit()
            return
        super().mouseDoubleClickEvent(event)


class TakeoffCanvasTab(QWidget):
    """Full PDF/Image on-screen takeoff workspace tab."""

    data_changed = Signal()

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self._doc: Optional[PlanDocument] = None
        self._pixmap_item: Optional[QGraphicsPixmapItem] = None
        self._px_per_meter: float = 0.0
        self._active_pts: List[QPointF] = []
        self._temp_graphics: List[object] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        # Toolbar Row 1: File, Page, DPI, Zoom
        bar1 = QHBoxLayout()
        self.btn_open = QPushButton("เปิดไฟล์แบบ PDF / รูปภาพ")
        self.btn_open.setProperty("variant", "accent")
        self.lbl_file = QLabel("ยังไม่ได้เปิดไฟล์แบบแปลน")
        self.lbl_file.setStyleSheet("color: #475569; font-weight: bold;")

        self.btn_prev_page = QPushButton("◀ หน้าก่อน")
        self.btn_prev_page.setProperty("variant", "secondary")
        self.btn_prev_page.setEnabled(False)

        self.sp_page = QSpinBox()
        self.sp_page.setPrefix("หน้า ")
        self.sp_page.setRange(1, 1)
        self.sp_page.setEnabled(False)

        self.lbl_page_total = QLabel("/ 1 หน้า")
        self.lbl_page_total.setStyleSheet("color: #334155; font-weight: bold;")

        self.btn_next_page = QPushButton("หน้าถัดไป ▶")
        self.btn_next_page.setProperty("variant", "secondary")
        self.btn_next_page.setEnabled(False)

        self.cb_page_jump = QComboBox()
        self.cb_page_jump.setMinimumWidth(150)
        self.cb_page_jump.setEnabled(False)

        self.cb_dpi = QComboBox()
        self.cb_dpi.addItems(["150 DPI", "200 DPI", "300 DPI"])

        self.btn_zoom_in = QPushButton("ซูม +")
        self.btn_zoom_in.setProperty("variant", "secondary")
        self.btn_zoom_out = QPushButton("ซูม -")
        self.btn_zoom_out.setProperty("variant", "secondary")
        self.btn_fit = QPushButton("พอดีจอ")
        self.btn_fit.setProperty("variant", "secondary")

        bar1.addWidget(self.btn_open)
        bar1.addWidget(self.lbl_file, stretch=1)
        bar1.addWidget(self.btn_prev_page)
        bar1.addWidget(self.sp_page)
        bar1.addWidget(self.lbl_page_total)
        bar1.addWidget(self.btn_next_page)
        bar1.addWidget(self.cb_page_jump)
        bar1.addWidget(self.cb_dpi)
        bar1.addWidget(self.btn_zoom_in)
        bar1.addWidget(self.btn_zoom_out)
        bar1.addWidget(self.btn_fit)
        root.addLayout(bar1)

        # Toolbar Row 2: Takeoff tools + Scale readout
        bar2 = QHBoxLayout()
        self.btn_pan = QPushButton("เลื่อนแบบ (Pan)")
        self.btn_cal = QPushButton("1. ตั้งมาตราส่วน (Scale)")
        self.btn_dist = QPushButton("2. วัดความยาว (ม.)")
        self.btn_area = QPushButton("3. วัดพื้นที่ (ตร.ม.)")
        self.btn_cnt = QPushButton("4. นับจำนวนจุด")
        self.btn_finish = QPushButton("จบเส้น/บันทึกจุด")
        self.btn_finish.setProperty("variant", "accent")
        self.btn_clear_cur = QPushButton("ยกเลิกที่กำลังวาด")
        self.btn_clear_cur.setProperty("variant", "secondary")

        self.lbl_scale = QLabel("มาตราส่วน: ยังไม่ได้ตั้งค่า")
        self.lbl_scale.setStyleSheet(
            "background: #fef3c7; color: #92400e; padding: 4px 10px; border-radius: 4px; font-weight: bold;"
        )

        for b in (self.btn_pan, self.btn_cal, self.btn_dist, self.btn_area, self.btn_cnt):
            b.setProperty("variant", "secondary")
            bar2.addWidget(b)
        bar2.addWidget(self.btn_finish)
        bar2.addWidget(self.btn_clear_cur)
        bar2.addStretch()
        bar2.addWidget(self.lbl_scale)
        root.addLayout(bar2)

        # Splitter: Left Canvas | Right Measurement Table
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.scene = QGraphicsScene(self)
        self.view = PlanGraphicsView(self.scene)
        splitter.addWidget(self.view)

        # Right panel
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(6, 0, 0, 0)
        rlay.addWidget(QLabel("<b>รายการวัดบนแบบ (คลิกขวาหรือดับเบิลคลิกเพื่อจบการวัด)</b>"))

        self.meas_table = QTableWidget(0, 4)
        self.meas_table.setHorizontalHeaderLabels(["ชื่อรายการ", "ประเภท", "ค่าที่วัดได้", "หน่วย"])
        self.meas_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.meas_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.meas_table.horizontalHeader().setStretchLastSection(True)
        self.meas_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.meas_table.verticalHeader().setVisible(False)
        rlay.addWidget(self.meas_table, stretch=1)

        # Send to Takeoff controls
        rlay.addWidget(QLabel("ส่งค่าที่เลือกเข้าหมวดถอดแบบ:"))
        self.cb_target = QComboBox()
        self.cb_target.addItems([
            "คาน คสล. (ใช้ความยาว ม.)",
            "พื้น คสล. หล่อในที่ (ใช้พื้นที่ ตร.ม.)",
            "พื้นแผ่นสำเร็จรูป (ใช้พื้นที่ ตร.ม.)",
            "ฐานราก (ใช้จำนวนนับ)",
            "เสา คสล. (ใช้จำนวนนับ)",
            "โครงหลังคาเหล็ก (ใช้ความยาว ม.)",
            "วัสดุมุงหลังคา (ใช้พื้นที่ ตร.ม.)",
        ])
        rlay.addWidget(self.cb_target)

        btn_row = QHBoxLayout()
        self.btn_send = QPushButton("ส่งค่าเข้าถอดแบบ ->")
        self.btn_send.setProperty("variant", "accent")
        self.btn_del_m = QPushButton("ลบรายการ")
        self.btn_del_m.setProperty("variant", "danger")
        btn_row.addWidget(self.btn_send)
        btn_row.addWidget(self.btn_del_m)
        rlay.addLayout(btn_row)

        splitter.addWidget(right)
        splitter.setSizes([820, 340])
        root.addWidget(splitter, stretch=1)

        self.lbl_hint = QLabel(
            "คำแนะนำ: 1) เปิดไฟล์ PDF/รูปภาพแบบแปลน (รองรับหลายหน้า — ใช้ปุ่ม ◀/▶ หรือเลือกหน้า)  "
            "2) กด 'ตั้งมาตราส่วน' แล้วคลิก 2 จุดที่ทราบระยะจริงบนแบบ  3) วัดระยะ/พื้นที่/นับจุด แล้วส่งเข้าถอดแบบ"
        )
        self.lbl_hint.setProperty("role", "summary-bar")
        root.addWidget(self.lbl_hint)

        # Wiring
        self.btn_open.clicked.connect(self._open_plan)
        self.btn_prev_page.clicked.connect(lambda: self.go_to_page(self.sp_page.value() - 1))
        self.btn_next_page.clicked.connect(lambda: self.go_to_page(self.sp_page.value() + 1))
        self.sp_page.valueChanged.connect(self._on_page_spin_changed)
        self.cb_page_jump.currentIndexChanged.connect(self._on_page_jump_changed)
        self.cb_dpi.currentIndexChanged.connect(self._render_current_page)
        self.btn_zoom_in.clicked.connect(lambda: self.view.scale(1.2, 1.2))
        self.btn_zoom_out.clicked.connect(lambda: self.view.scale(1 / 1.2, 1 / 1.2))
        self.btn_fit.clicked.connect(self._fit_view)

        self.btn_pan.clicked.connect(lambda: self._switch_mode("pan"))
        self.btn_cal.clicked.connect(lambda: self._switch_mode("calibrate"))
        self.btn_dist.clicked.connect(lambda: self._switch_mode("distance"))
        self.btn_area.clicked.connect(lambda: self._switch_mode("area"))
        self.btn_cnt.clicked.connect(lambda: self._switch_mode("count"))
        self.btn_finish.clicked.connect(self._finish_current)
        self.btn_clear_cur.clicked.connect(self._clear_active_drawing)

        self.view.point_clicked.connect(self._on_canvas_click)
        self.view.finish_requested.connect(self._finish_current)
        self.btn_send.clicked.connect(self._send_to_takeoff)
        self.btn_del_m.clicked.connect(self._delete_measurement)

        self.refresh_table()

    def set_project(self, project: Project) -> None:
        self.project = project
        self.refresh_table()

    def _open_plan(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "เลือกไฟล์แบบแปลน PDF หรือรูปภาพ",
            "",
            "แบบแปลน (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp)",
        )
        if not path:
            return
        self.load_plan_file(path)

    def go_to_page(self, page_1based: int) -> None:
        if not self._doc:
            return
        pg = max(1, min(self._doc.page_count, int(page_1based)))
        if pg != self.sp_page.value():
            self.sp_page.setValue(pg)

    def _on_page_spin_changed(self, pg: int) -> None:
        self._sync_page_controls(pg)
        self._render_current_page()
        self._fit_view()

    def _on_page_jump_changed(self, idx: int) -> None:
        pg = self.cb_page_jump.itemData(idx)
        if isinstance(pg, int) and pg != self.sp_page.value():
            self.sp_page.setValue(pg)

    def _sync_page_controls(self, pg: int) -> None:
        total = self._doc.page_count if self._doc else 1
        self.btn_prev_page.setEnabled(total > 1 and pg > 1)
        self.btn_next_page.setEnabled(total > 1 and pg < total)
        self.cb_page_jump.blockSignals(True)
        j_idx = self.cb_page_jump.findData(pg)
        if j_idx >= 0:
            self.cb_page_jump.setCurrentIndex(j_idx)
        self.cb_page_jump.blockSignals(False)

    def load_plan_file(
        self,
        path: str,
        initial_page: int = 1,
        highlight_pages: Optional[List[int]] = None,
    ) -> bool:
        """Programmatically open a PDF or image plan file on the canvas with multi-page navigation."""
        try:
            if self._doc:
                self._doc.close()
            self._doc = PlanDocument(path)
        except Exception as exc:
            QMessageBox.critical(self, "เปิดไฟล์ไม่สำเร็จ", str(exc))
            return False

        total = max(1, self._doc.page_count)
        start_pg = max(1, min(total, int(initial_page)))
        hl_set = set(highlight_pages or [])

        self.lbl_file.setText(f"{Path(path).name} ({total} หน้า)" if total > 1 else Path(path).name)
        self.lbl_page_total.setText(f"/ {total} หน้า")

        self.sp_page.blockSignals(True)
        self.sp_page.setRange(1, total)
        self.sp_page.setValue(start_pg)
        self.sp_page.setEnabled(total > 1)
        self.sp_page.blockSignals(False)

        self.cb_page_jump.blockSignals(True)
        self.cb_page_jump.clear()
        scans = self._doc.scan_all_pages() if total > 1 else []
        for p_num in range(1, total + 1):
            star = "★ " if p_num in hl_set else ""
            snip = ""
            if scans and p_num <= len(scans) and scans[p_num - 1].has_text:
                snip = f" — {scans[p_num - 1].title_snippet[:24]}"
            self.cb_page_jump.addItem(f"{star}หน้า {p_num}{snip}", p_num)
        self.cb_page_jump.setEnabled(total > 1)
        self.cb_page_jump.blockSignals(False)

        self._sync_page_controls(start_pg)
        self._px_per_meter = 0.0
        self.lbl_scale.setText("มาตราส่วน: ยังไม่ได้ตั้งค่า")
        self._render_current_page()
        self._fit_view()
        return True

    def _render_current_page(self) -> None:
        if not self._doc:
            return
        dpi = int(self.cb_dpi.currentText().split()[0])
        page_idx = self.sp_page.value() - 1
        try:
            page = self._doc.render_page(page_idx, dpi=dpi)
        except Exception as exc:
            QMessageBox.critical(self, "แสดงผลหน้าแบบไม่สำเร็จ", str(exc))
            return
        pix = QPixmap()
        pix.loadFromData(page.png_bytes)
        self.scene.clear()
        self._temp_graphics.clear()
        self._active_pts.clear()
        self._pixmap_item = self.scene.addPixmap(pix)
        self.scene.setSceneRect(self._pixmap_item.boundingRect())

    def _fit_view(self) -> None:
        if self._pixmap_item:
            self.view.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def _switch_mode(self, mode: str) -> None:
        self._clear_active_drawing()
        self.view.set_mode(mode)
        hints = {
            "pan": "โหมดเลื่อนแบบ: ลากเมาส์เพื่อเลื่อนดูแบบ และหมุนลูกกลิ้งเมาส์เพื่อซูม",
            "calibrate": "โหมดตั้งมาตราส่วน: คลิกจุดที่ 1 และจุดที่ 2 บนเส้นบอกระยะที่ทราบความยาวจริง",
            "distance": "โหมดวัดความยาว: คลิกตามแนวเส้นที่ต้องการวัด จากนั้นคลิกขวาหรือกด 'จบเส้น'",
            "area": "โหมดวัดพื้นที่: คลิกมุมรูปหลายเหลี่ยมให้ครบอย่างน้อย 3 จุด แล้วคลิกขวาหรือกด 'จบเส้น'",
            "count": "โหมดนับจำนวน: คลิกทีละจุดเพื่อวางหมุดนับ (เช่น เสา/ฐานราก) แล้วคลิกขวาหรือกด 'บันทึกจุด'",
        }
        self.lbl_hint.setText(hints.get(mode, ""))

    def _clear_active_drawing(self) -> None:
        for item in self._temp_graphics:
            if item.scene() == self.scene:
                self.scene.removeItem(item)
        self._temp_graphics.clear()
        self._active_pts.clear()

    def _on_canvas_click(self, pt: QPointF) -> None:
        if not self._pixmap_item:
            QMessageBox.information(self, "แจ้งเตือน", "กรุณาเปิดไฟล์แบบแปลน PDF หรือรูปภาพก่อน")
            return

        mode = self.view.mode
        if mode in ("distance", "area") and self._px_per_meter <= 0:
            QMessageBox.warning(
                self,
                "ยังไม่ได้ตั้งมาตราส่วน",
                "กรุณากดปุ่ม '1. ตั้งมาตราส่วน (Scale)' และคลิก 2 จุดที่ทราบระยะจริงก่อนวัดระยะ/พื้นที่",
            )
            return

        self._active_pts.append(pt)
        color = {
            "calibrate": QColor("#d97706"),
            "distance": QColor("#2563eb"),
            "area": QColor("#059669"),
            "count": QColor("#dc2626"),
        }.get(mode, QColor("#2563eb"))

        r = 5.0
        dot = QGraphicsEllipseItem(pt.x() - r, pt.y() - r, 2 * r, 2 * r)
        dot.setPen(QPen(color, 2))
        dot.setBrush(QBrush(color))
        self.scene.addItem(dot)
        self._temp_graphics.append(dot)

        if mode == "count":
            tag = QGraphicsTextItem(str(len(self._active_pts)))
            tag.setDefaultTextColor(color)
            tag.setFont(QFont("Tahoma", 10, QFont.Weight.Bold))
            tag.setPos(pt.x() + 6, pt.y() - 12)
            self.scene.addItem(tag)
            self._temp_graphics.append(tag)
            self.lbl_hint.setText(
                f"กำลังนับจำนวน: {len(self._active_pts)} จุด (คลิกขวาหรือกด 'จบเส้น/บันทึกจุด' เพื่อบันทึก)"
            )
            return

        if len(self._active_pts) >= 2:
            p1, p2 = self._active_pts[-2], self._active_pts[-1]
            line = QGraphicsLineItem(p1.x(), p1.y(), p2.x(), p2.y())
            line.setPen(QPen(color, 2.5))
            self.scene.addItem(line)
            self._temp_graphics.append(line)

        if mode == "calibrate" and len(self._active_pts) == 2:
            p1, p2 = self._active_pts
            px_dist = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
            real_m, ok = QInputDialog.getDouble(
                self,
                "ตั้งค่ามาตราส่วนแบบแปลน",
                f"ระยะห่างบนหน้าจอ = {px_dist:.1f} px\nกรอกระยะจริงตามแบบ (เมตร):",
                4.0,
                0.01,
                1000.0,
                3,
            )
            self._clear_active_drawing()
            if ok and real_m > 0 and px_dist > 0:
                self._px_per_meter = px_dist / real_m
                self.lbl_scale.setText(f"มาตราส่วน: {self._px_per_meter:.2f} px/ม.")
                self.lbl_scale.setStyleSheet(
                    "background: #d1fae5; color: #065f46; padding: 4px 10px; border-radius: 4px; font-weight: bold;"
                )
                self._switch_mode("distance")

    def _finish_current(self) -> None:
        mode = self.view.mode
        pts = list(self._active_pts)
        if not pts:
            return

        if mode == "distance":
            if len(pts) < 2:
                return
            px_len = sum(
                math.hypot(pts[i + 1].x() - pts[i].x(), pts[i + 1].y() - pts[i].y())
                for i in range(len(pts) - 1)
            )
            val_m = px_len / self._px_per_meter
            label, ok = QInputDialog.getText(
                self,
                "บันทึกความยาวที่วัดได้",
                f"ความยาวรวม = {val_m:.2f} เมตร\nตั้งชื่อรายการ (เช่น คาน B1 ชั้น 1):",
                text=f"วัดระยะ-{len(self.project.measurements) + 1}",
            )
            if ok and label.strip():
                self.project.measurements.append(
                    TakeoffMeasurement(
                        label=label.strip(),
                        kind="distance",
                        value=round(val_m, 3),
                        unit="ม.",
                        plan_file=str(self._doc.path) if self._doc else "",
                        page_index=self.sp_page.value() - 1,
                        points=[(p.x(), p.y()) for p in pts],
                    )
                )
                self.refresh_table()
                self.data_changed.emit()

        elif mode == "area":
            if len(pts) < 3:
                QMessageBox.information(self, "แจ้งเตือน", "กรุณาคลิกอย่างน้อย 3 จุดเพื่อคำนวณพื้นที่")
                return
            poly = QGraphicsPolygonItem(QPolygonF(pts))
            poly.setPen(QPen(QColor("#059669"), 2))
            poly.setBrush(QBrush(QColor(5, 150, 105, 55)))
            self.scene.addItem(poly)
            area_m2 = _polygon_area_px(pts) / (self._px_per_meter ** 2)
            label, ok = QInputDialog.getText(
                self,
                "บันทึกพื้นที่ที่วัดได้",
                f"พื้นที่รวม = {area_m2:.2f} ตร.ม.\nตั้งชื่อรายการ (เช่น พื้น PS1 ชั้น 1):",
                text=f"วัดพื้นที่-{len(self.project.measurements) + 1}",
            )
            if ok and label.strip():
                self.project.measurements.append(
                    TakeoffMeasurement(
                        label=label.strip(),
                        kind="area",
                        value=round(area_m2, 3),
                        unit="ตร.ม.",
                        plan_file=str(self._doc.path) if self._doc else "",
                        page_index=self.sp_page.value() - 1,
                        points=[(p.x(), p.y()) for p in pts],
                    )
                )
                self.refresh_table()
                self.data_changed.emit()

        elif mode == "count":
            cnt = len(pts)
            label, ok = QInputDialog.getText(
                self,
                "บันทึกจำนวนที่นับได้",
                f"จำนวนทั้งหมด = {cnt} จุด\nตั้งชื่อรายการ (เช่น เสา C1 ชั้น 1):",
                text=f"นับจำนวน-{len(self.project.measurements) + 1}",
            )
            if ok and label.strip():
                self.project.measurements.append(
                    TakeoffMeasurement(
                        label=label.strip(),
                        kind="count",
                        value=float(cnt),
                        unit="จุด",
                        plan_file=str(self._doc.path) if self._doc else "",
                        page_index=self.sp_page.value() - 1,
                        points=[(p.x(), p.y()) for p in pts],
                    )
                )
                self.refresh_table()
                self.data_changed.emit()

        # Keep finished overlay visible on plan, reset active points only
        self._active_pts.clear()
        self._temp_graphics.clear()

    def refresh_table(self) -> None:
        items = self.project.measurements
        self.meas_table.setRowCount(len(items))
        kind_map = {"distance": "ความยาว", "area": "พื้นที่", "count": "นับจำนวน"}
        for row, m in enumerate(items):
            self.meas_table.setItem(row, 0, QTableWidgetItem(m.label))
            self.meas_table.setItem(row, 1, QTableWidgetItem(kind_map.get(m.kind, m.kind)))
            val_txt = f"{int(m.value)}" if m.kind == "count" else f"{m.value:,.2f}"
            it_v = QTableWidgetItem(val_txt)
            it_v.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.meas_table.setItem(row, 2, it_v)
            self.meas_table.setItem(row, 3, QTableWidgetItem(m.unit))

    def _delete_measurement(self) -> None:
        row = self.meas_table.currentRow()
        if 0 <= row < len(self.project.measurements):
            self.project.measurements.pop(row)
            self.refresh_table()
            self.data_changed.emit()

    def _send_to_takeoff(self) -> None:
        row = self.meas_table.currentRow()
        if row < 0 or row >= len(self.project.measurements):
            QMessageBox.information(self, "แจ้งเตือน", "กรุณาเลือกรายการวัดจากตารางด้านขวาก่อน")
            return
        m = self.project.measurements[row]
        target = self.cb_target.currentText()

        if target.startswith("คาน"):
            self.project.beams.append(
                BeamItem(
                    code=f"B-{len(self.project.beams) + 1}",
                    description=f"{m.label} (จากแบบแปลน)",
                    count=1,
                    length_m=max(0.1, m.value),
                )
            )
        elif target.startswith("พื้น คสล."):
            self.project.slabs.append(
                SlabItem(
                    code=f"S-{len(self.project.slabs) + 1}",
                    description=f"{m.label} (จากแบบแปลน)",
                    slab_type="cast_in_place",
                    area_override_m2=max(0.1, m.value),
                )
            )
        elif target.startswith("พื้นแผ่นสำเร็จรูป"):
            self.project.slabs.append(
                SlabItem(
                    code=f"PS-{len(self.project.slabs) + 1}",
                    description=f"{m.label} (จากแบบแปลน)",
                    slab_type="precast_plank",
                    area_override_m2=max(0.1, m.value),
                )
            )
        elif target.startswith("ฐานราก"):
            self.project.footings.append(
                FootingItem(
                    code=f"F-{len(self.project.footings) + 1}",
                    description=f"{m.label} (นับจากแบบแปลน)",
                    count=max(1, int(round(m.value))),
                )
            )
        elif target.startswith("เสา"):
            self.project.columns.append(
                ColumnItem(
                    code=f"C-{len(self.project.columns) + 1}",
                    description=f"{m.label} (นับจากแบบแปลน)",
                    count=max(1, int(round(m.value))),
                )
            )
        elif target.startswith("โครงหลังคาเหล็ก"):
            self.project.steel_roofs.append(
                SteelRoofItem(
                    code=f"RF-{len(self.project.steel_roofs) + 1}",
                    member_type="จันทัน/โครงถัก",
                    description=f"{m.label} (จากแบบแปลน)",
                    count=1,
                    length_m=max(0.1, m.value),
                )
            )
        elif target.startswith("วัสดุมุงหลังคา"):
            self.project.steel_roofs.append(
                SteelRoofItem(
                    code=f"SH-{len(self.project.steel_roofs) + 1}",
                    member_type="วัสดุมุงหลังคา",
                    description=f"{m.label} (จากแบบแปลน)",
                    profile_name="",
                    count=1,
                    length_m=0.0,
                    area_m2=max(0.1, m.value),
                    paint_coats=0,
                )
            )

        self.data_changed.emit()
        QMessageBox.information(
            self,
            "ส่งข้อมูลสำเร็จ",
            f"ส่ง '{m.label}' ({m.value:,.2f} {m.unit}) เข้าหมวด {target} เรียบร้อยแล้ว\n"
            "สามารถเข้าไปปรับขนาดหน้าตัดและเหล็กเสริมในแท็บหมวดงานได้ทันที",
        )
