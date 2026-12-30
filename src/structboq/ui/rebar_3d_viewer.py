"""Interactive 3D Rebar Visualization & Calculation Formula Inspector for PySide6.

Uses pure QPainter 3D perspective projection (no OpenGL driver dependencies) so it works
reliably across Windows, macOS, and Linux desktops. Supports:
- 360-degree drag orbit + scroll zoom + camera presets (Isometric / Top / Front / Side)
- Translucent concrete shell toggle
- Click any rebar group to highlight those exact 3D bars and inspect the step-by-step formula
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPen, QPolygonF, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.models import Project
from ..engines.rebar_3d import ConcreteBox3D, Point3D, Rebar3DModel, build_rebar_3d_model


class Rebar3DCanvas(QWidget):
    """Lightweight interactive 3D software-projected viewport for concrete + rebar cages."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(420, 340)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        self._model: Optional[Rebar3DModel] = None
        self._selected_group_id: Optional[str] = None  # None = show all highlighted
        self._show_concrete: bool = True

        # Camera orbit angles (radians) and zoom factor
        self._yaw: float = math.radians(-38.0)
        self._pitch: float = math.radians(26.0)
        self._zoom: float = 1.0
        self._last_pos: Optional[QPointF] = None

    def set_model(self, model: Optional[Rebar3DModel]) -> None:
        self._model = model
        self._selected_group_id = None
        self._zoom = 1.0
        self.update()

    def set_selected_group(self, group_id: Optional[str]) -> None:
        self._selected_group_id = group_id
        self.update()

    def set_show_concrete(self, show: bool) -> None:
        self._show_concrete = show
        self.update()

    def set_camera(self, yaw_deg: float, pitch_deg: float) -> None:
        self._yaw = math.radians(yaw_deg)
        self._pitch = math.radians(pitch_deg)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._last_pos = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._last_pos is not None:
            delta = event.position() - self._last_pos
            self._last_pos = event.position()
            self._yaw += delta.x() * 0.01
            self._pitch = max(-math.pi * 0.48, min(math.pi * 0.48, self._pitch + delta.y() * 0.01))
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._last_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def wheelEvent(self, event: QWheelEvent) -> None:
        factor = 1.12 if event.angleDelta().y() > 0 else 1.0 / 1.12
        self._zoom = max(0.35, min(3.5, self._zoom * factor))
        self.update()

    def _project(
        self,
        pt: Point3D,
        center: Point3D,
        scale: float,
        cx_px: float,
        cy_px: float,
    ) -> Tuple[QPointF, float]:
        """Rotate 3D point around model center (Z-up) and apply perspective projection."""
        x = pt[0] - center[0]
        y = pt[1] - center[1]
        z = pt[2] - center[2]

        cy, sy = math.cos(self._yaw), math.sin(self._yaw)
        cp, sp = math.cos(self._pitch), math.sin(self._pitch)

        # Rotate around Z (yaw)
        x1 = x * cy - y * sy
        y1 = x * sy + y * cy
        z1 = z

        # Tilt around X (pitch) so Z points up on screen
        y2 = y1 * cp - z1 * sp
        z2 = y1 * sp + z1 * cp

        # Perspective foreshortening
        cam_dist = 8.0
        persp = cam_dist / max(1.5, cam_dist - y2 * 0.35)
        sx = cx_px + x1 * scale * persp
        sy_px = cy_px - z2 * scale * persp
        return (QPointF(sx, sy_px), y2)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#0f172a"))

        if not self._model:
            p.setPen(QColor("#94a3b8"))
            p.setFont(QFont("Tahoma", 11))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "เลือกชิ้นส่วนโครงสร้างเพื่อดูการเสริมเหล็ก 3 มิติ")
            return

        (min_x, min_y, min_z), (max_x, max_y, max_z) = self._model.bounds()
        center = ((min_x + max_x) * 0.5, (min_y + max_y) * 0.5, (min_z + max_z) * 0.5)
        span = max(0.3, max(max_x - min_x, max_y - min_y, max_z - min_z))
        scale = (min(w, h) * 0.58 / span) * self._zoom
        cx_px, cy_px = w * 0.5, h * 0.52

        # 1. Draw translucent concrete boxes (back faces & wireframe)
        if self._show_concrete:
            for box in self._model.concrete_boxes:
                self._draw_concrete_box(p, box, center, scale, cx_px, cy_px)
            for pl in self._model.concrete_polylines:
                pts2d = [self._project(pt, center, scale, cx_px, cy_px)[0] for pt in pl]
                if len(pts2d) >= 2:
                    p.setPen(QPen(QColor(148, 163, 184, 150), 1.5))
                    p.drawPolyline(QPolygonF(pts2d))

        # 2. Draw rebar polylines sorted roughly by depth (non-selected first, selected bright on top)
        draw_items: List[Tuple[int, float, QColor, float, List[QPointF]]] = []
        for grp in self._model.rebar_groups:
            is_selected = self._selected_group_id is None or self._selected_group_id == grp.group_id
            base_col = QColor(grp.color_hex)
            if is_selected:
                col = base_col
                width = 3.2 if self._selected_group_id is not None else 2.5
                priority = 1
            else:
                col = QColor(base_col.red(), base_col.green(), base_col.blue(), 45)
                width = 1.2
                priority = 0

            for pl in grp.polylines:
                proj = [self._project(pt, center, scale, cx_px, cy_px) for pt in pl]
                if len(proj) < 2:
                    continue
                avg_depth = sum(d for _, d in proj) / len(proj)
                draw_items.append((priority, avg_depth, col, width, [pt2 for pt2, _ in proj]))

        draw_items.sort(key=lambda item: (item[0], item[1]))
        for _, _, col, width, pts2d in draw_items:
            pen = QPen(col, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPolyline(QPolygonF(pts2d))

        # 3. Draw 3D axis indicator in bottom-left corner
        self._draw_axes(p, 46, h - 42)

        # 4. Hint overlay
        p.setPen(QColor("#94a3b8"))
        p.setFont(QFont("Tahoma", 9))
        p.drawText(12, 22, "ลากเมาส์เพื่อหมุน 360° | หมุนลูกกลิ้งเพื่อซูม | คลิกกลุ่มเหล็กด้านขวาเพื่อเน้นเฉพาะเส้นที่คิด")

    def _draw_concrete_box(
        self,
        p: QPainter,
        b: ConcreteBox3D,
        center: Point3D,
        scale: float,
        cx_px: float,
        cy_px: float,
    ) -> None:
        verts = [
            (b.x0, b.y0, b.z0), (b.x1, b.y0, b.z0), (b.x1, b.y1, b.z0), (b.x0, b.y1, b.z0),
            (b.x0, b.y0, b.z1), (b.x1, b.y0, b.z1), (b.x1, b.y1, b.z1), (b.x0, b.y1, b.z1),
        ]
        proj = [self._project(v, center, scale, cx_px, cy_px) for v in verts]
        faces = [
            (0, 1, 2, 3), (4, 5, 6, 7),
            (0, 1, 5, 4), (2, 3, 7, 6),
            (1, 2, 6, 5), (0, 3, 7, 4),
        ]
        face_list = []
        for f in faces:
            depth = sum(proj[i][1] for i in f) * 0.25
            poly = QPolygonF([proj[i][0] for i in f])
            face_list.append((depth, poly))
        face_list.sort(key=lambda x: x[0])

        p.setPen(QPen(QColor(148, 163, 184, 120), 1.1))
        p.setBrush(QBrush(QColor(148, 163, 184, 28)))
        for _, poly in face_list:
            p.drawPolygon(poly)

    def _draw_axes(self, p: QPainter, ox: float, oy: float) -> None:
        origin = (0.0, 0.0, 0.0)
        axis_len = 0.28
        for vec, col, lbl in (
            ((axis_len, 0.0, 0.0), "#ef4444", "X"),
            ((0.0, axis_len, 0.0), "#22c55e", "Y"),
            ((0.0, 0.0, axis_len), "#3b82f6", "Z"),
        ):
            p0, _ = self._project(origin, origin, 90.0, ox, oy)
            p1, _ = self._project(vec, origin, 90.0, ox, oy)
            p.setPen(QPen(QColor(col), 2.0))
            p.drawLine(p0, p1)
            p.setFont(QFont("Tahoma", 8, QFont.Weight.Bold))
            p.drawText(p1 + QPointF(3, 3), lbl)


class Rebar3DInspectorWidget(QWidget):
    """Combined 3D viewport + interactive rebar group highlighter + step-by-step calculation viewer."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._model: Optional[Rebar3DModel] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        # Header + Camera controls
        top = QHBoxLayout()
        self.lbl_title = QLabel("<b>การเสริมเหล็ก 3 มิติและวิธีการคำนวณ</b>")
        self.lbl_title.setStyleSheet("font-size: 11pt; color: #1e3a5f;")
        top.addWidget(self.lbl_title, stretch=1)

        self.chk_conc = QCheckBox("แสดงคอนกรีตโปร่งแสง")
        self.chk_conc.setChecked(True)
        btn_iso = QPushButton("มุม 3D")
        btn_top = QPushButton("ด้านบน")
        btn_front = QPushButton("ด้านหน้า")
        btn_side = QPushButton("ด้านข้าง")
        for b in (btn_iso, btn_top, btn_front, btn_side):
            b.setProperty("variant", "secondary")
            top.addWidget(b)
        top.addWidget(self.chk_conc)
        root.addLayout(top)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: 3D Canvas
        self.canvas = Rebar3DCanvas()
        splitter.addWidget(self.canvas)

        # Right: Rebar Groups + Step-by-Step Formulas
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(6, 0, 0, 0)
        rlay.setSpacing(6)

        self.lbl_subtitle = QLabel("")
        self.lbl_subtitle.setStyleSheet("color: #475569; font-weight: bold;")
        rlay.addWidget(self.lbl_subtitle)

        grp_hdr = QHBoxLayout()
        grp_hdr.addWidget(QLabel("<b>คลิกเลือกกลุ่มเหล็ก เพื่อเน้นเส้นนั้นใน 3 มิติ และดูสูตรคำนวณ:</b>"))
        grp_hdr.addStretch()
        self.btn_show_all = QPushButton("แสดงครบทุกเส้น")
        self.btn_show_all.setProperty("variant", "secondary")
        grp_hdr.addWidget(self.btn_show_all)
        rlay.addLayout(grp_hdr)

        self.grp_table = QTableWidget(0, 6)
        self.grp_table.setHorizontalHeaderLabels([
            "สี",
            "กลุ่มเหล็กเสริมที่คิด",
            "เส้น/ชุด",
            "ยาวตัด (ม.)",
            "ยาวรวม (ม.)",
            "สุทธิ (กก.)",
        ])
        self.grp_table.setAlternatingRowColors(True)
        self.grp_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.grp_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grp_table.horizontalHeader().setStretchLastSection(True)
        self.grp_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.grp_table.verticalHeader().setVisible(False)
        rlay.addWidget(self.grp_table, stretch=1)

        rlay.addWidget(QLabel("<b>วิธีการคำนวณละเอียด (Calculation Steps):</b>"))
        self.formula_box = QTextEdit()
        self.formula_box.setReadOnly(True)
        self.formula_box.setMinimumHeight(180)
        self.formula_box.setStyleSheet(
            "background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px;"
        )
        rlay.addWidget(self.formula_box, stretch=1)

        splitter.addWidget(right)
        splitter.setSizes([580, 480])
        root.addWidget(splitter, stretch=1)

        # Wiring
        self.chk_conc.stateChanged.connect(lambda _: self.canvas.set_show_concrete(self.chk_conc.isChecked()))
        btn_iso.clicked.connect(lambda: self.canvas.set_camera(-38, 26))
        btn_top.clicked.connect(lambda: self.canvas.set_camera(0, 88))
        btn_front.clicked.connect(lambda: self.canvas.set_camera(0, 4))
        btn_side.clicked.connect(lambda: self.canvas.set_camera(90, 4))
        self.btn_show_all.clicked.connect(self._show_all_groups)
        self.grp_table.itemSelectionChanged.connect(self._on_group_selected)

    def set_model(self, model: Optional[Rebar3DModel]) -> None:
        self._model = model
        self.canvas.set_model(model)
        if not model:
            self.lbl_title.setText("<b>การเสริมเหล็ก 3 มิติและวิธีการคำนวณ</b>")
            self.lbl_subtitle.setText("ไม่มีข้อมูลชิ้นส่วน คสล. ให้แสดงผล")
            self.grp_table.setRowCount(0)
            self.formula_box.setPlainText("")
            return

        self.lbl_title.setText(f"<b>{model.title}</b>")
        self.lbl_subtitle.setText(
            f"{model.subtitle}  |  รวมเหล็กสุทธิ {model.total_net_weight_kg:,.2f} กก. "
            f"(รวมเผื่อ {model.total_gross_weight_kg:,.2f} กก.)"
        )
        self.grp_table.setRowCount(len(model.rebar_groups))
        for r, g in enumerate(model.rebar_groups):
            swatch = QTableWidgetItem("■")
            swatch.setForeground(QBrush(QColor(g.color_hex)))
            swatch.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            swatch.setFlags(swatch.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.grp_table.setItem(r, 0, swatch)

            vals = [
                (g.name, False),
                (f"{g.bar_count_per_unit} × {g.unit_count}", True),
                (f"{g.cut_length_m:.3f}", True),
                (f"{g.total_length_m:,.2f}", True),
                (f"{g.net_weight_kg:,.2f}", True),
            ]
            for c, (txt, ralign) in enumerate(vals, start=1):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if ralign:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.grp_table.setItem(r, c, it)

        self._render_all_formulas()

    def _show_all_groups(self) -> None:
        self.grp_table.clearSelection()
        self.canvas.set_selected_group(None)
        self._render_all_formulas()

    def _on_group_selected(self) -> None:
        if not self._model:
            return
        row = self.grp_table.currentRow()
        if 0 <= row < len(self._model.rebar_groups):
            grp = self._model.rebar_groups[row]
            self.canvas.set_selected_group(grp.group_id)
            lines = [
                f"▶ กลุ่มเหล็กที่กำลังไฮไลต์ใน 3 มิติ: {grp.name}",
                f"   ขนาดเหล็ก: {grp.bar_size} ({grp.weight_per_m:.3f} กก./ม.) | เผื่อ {grp.waste_pct:.0f}%",
                "-" * 54,
            ] + grp.formula_steps
            self.formula_box.setPlainText("\n".join(lines))

    def _render_all_formulas(self) -> None:
        if not self._model:
            return
        blocks = list(self._model.general_notes)
        for g in self._model.rebar_groups:
            blocks.append("")
            blocks.append(f"■ {g.name}")
            blocks.extend(f"   {s}" for s in g.formula_steps)
        self.formula_box.setPlainText("\n".join(blocks))


class Rebar3DInspectorDialog(QDialog):
    """Modal dialog showing 3D rebar cage and formulas for a single selected element."""

    def __init__(self, model: Rebar3DModel, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"ดูการเสริมเหล็ก 3 มิติ & วิธีคำนวณ — {model.code}")
        self.resize(1120, 680)
        lay = QVBoxLayout(self)
        self.inspector = Rebar3DInspectorWidget(self)
        self.inspector.set_model(model)
        lay.addWidget(self.inspector, stretch=1)

        btn_close = QPushButton("ปิดหน้าต่าง")
        btn_close.setProperty("variant", "secondary")
        btn_close.clicked.connect(self.accept)
        h = QHBoxLayout()
        h.addStretch()
        h.addWidget(btn_close)
        lay.addLayout(h)


class Rebar3DSubTab(QWidget):
    """Embedded sub-tab inside Stage 2 (Takeoff) to browse every RC element in 3D + formulas."""

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self._items: list = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        bar = QFrame()
        bar.setStyleSheet("background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px;")
        blay = QHBoxLayout(bar)
        blay.setContentsMargins(10, 6, 10, 6)
        blay.addWidget(QLabel("<b>เลือกชิ้นส่วนโครงสร้างที่ต้องการตรวจเหล็กเสริม 3 มิติ:</b>"))
        self.cb_elem = QComboBox()
        self.cb_elem.setMinimumWidth(320)
        blay.addWidget(self.cb_elem, stretch=1)
        lay.addWidget(bar)

        self.inspector = Rebar3DInspectorWidget(self)
        lay.addWidget(self.inspector, stretch=1)

        self.cb_elem.currentIndexChanged.connect(self._on_elem_changed)
        self.refresh()

    def set_project(self, project: Project) -> None:
        self.project = project
        self.refresh()

    def refresh(self) -> None:
        prev_idx = self.cb_elem.currentIndex()
        self._items = []
        self.cb_elem.blockSignals(True)
        self.cb_elem.clear()

        for f in self.project.footings:
            self._items.append(f)
            self.cb_elem.addItem(f"[ฐานราก] {f.code} — {f.description} ({f.count} ฐาน)")
        for c in self.project.columns:
            self._items.append(c)
            self.cb_elem.addItem(f"[เสา {c.floor_level}] {c.code} — {c.description} ({c.count} ต้น)")
        for b in self.project.beams:
            self._items.append(b)
            self.cb_elem.addItem(f"[คาน {b.floor_level}] {b.code} — {b.description} (ยาว {b.length_m:.1f} ม.)")
        for s in self.project.slabs:
            self._items.append(s)
            self.cb_elem.addItem(f"[พื้น {s.floor_level}] {s.code} — {s.description}")
        for st in self.project.stairs:
            self._items.append(st)
            self.cb_elem.addItem(f"[บันได] {st.code} — {st.description}")

        if self._items:
            idx = prev_idx if 0 <= prev_idx < len(self._items) else 0
            self.cb_elem.setCurrentIndex(idx)
        self.cb_elem.blockSignals(False)
        self._on_elem_changed()

    def _on_elem_changed(self) -> None:
        idx = self.cb_elem.currentIndex()
        if 0 <= idx < len(self._items):
            model = build_rebar_3d_model(self._items[idx], self.project.settings)
            self.inspector.set_model(model)
        else:
            self.inspector.set_model(None)
