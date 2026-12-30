"""CRUD table and form dialog tabs for all 5 structural categories."""

from __future__ import annotations

from copy import deepcopy
from typing import Callable, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    Project,
    SlabItem,
    StairItem,
    SteelRoofItem,
)
from ..core.standards import PILE_PRICE_KEYS
from ..engines import (
    calculate_beam,
    calculate_column,
    calculate_footing,
    calculate_slab,
    calculate_stair,
    calculate_steel_roof,
)


def _dspin(val: float, minimum: float = 0.0, maximum: float = 10000.0, decimals: int = 2, step: float = 0.05) -> QDoubleSpinBox:
    sb = QDoubleSpinBox()
    sb.setRange(minimum, maximum)
    sb.setDecimals(decimals)
    sb.setSingleStep(step)
    sb.setValue(float(val))
    return sb


def _ispin(val: int, minimum: int = 0, maximum: int = 10000) -> QSpinBox:
    sb = QSpinBox()
    sb.setRange(minimum, maximum)
    sb.setValue(int(val))
    return sb


def _combo(items: List[str], current: str = "") -> QComboBox:
    cb = QComboBox()
    cb.addItems(items)
    if current in items:
        cb.setCurrentText(current)
    return cb


def _item_cell(text: str, align_right: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if align_right:
        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    else:
        it.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return it


# =============================================================================
# Reusable Base CRUD Tab
# =============================================================================
class BaseElementTab(QWidget):
    """Generic CRUD table widget with Add / Edit / Duplicate / Delete / 3D Rebar + live summary bar."""

    data_changed = Signal()
    supports_3d_rebar: bool = True

    def __init__(self, project: Project, headers: List[str], title: str, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self._headers = headers

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Action toolbar
        top = QHBoxLayout()
        lbl = QLabel(title)
        lbl.setStyleSheet("font-size: 11.5pt; font-weight: bold; color: #1e3a5f;")
        top.addWidget(lbl)
        top.addStretch()

        self.btn_view_3d = QPushButton("🧊 ดูเหล็ก 3 มิติ + วิธีคำนวณ")
        self.btn_add = QPushButton("+ เพิ่มรายการ")
        self.btn_add.setProperty("variant", "accent")
        self.btn_edit = QPushButton("แก้ไข")
        self.btn_edit.setProperty("variant", "secondary")
        self.btn_dup = QPushButton("คัดลอกแถว")
        self.btn_dup.setProperty("variant", "secondary")
        self.btn_del = QPushButton("ลบ")
        self.btn_del.setProperty("variant", "danger")

        if self.supports_3d_rebar:
            top.addWidget(self.btn_view_3d)
        for btn in (self.btn_add, self.btn_edit, self.btn_dup, self.btn_del):
            top.addWidget(btn)
        layout.addLayout(top)

        # Table
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, stretch=1)

        # Summary strip
        self.summary_label = QLabel("")
        self.summary_label.setProperty("role", "summary-bar")
        layout.addWidget(self.summary_label)

        self.btn_view_3d.clicked.connect(self._on_view_3d)
        self.btn_add.clicked.connect(self._on_add)
        self.btn_edit.clicked.connect(self._on_edit)
        self.btn_dup.clicked.connect(self._on_duplicate)
        self.btn_del.clicked.connect(self._on_delete)
        self.table.doubleClicked.connect(lambda _: self._on_edit())

    def set_project(self, project: Project) -> None:
        self.project = project
        self.refresh()

    def _get_items(self) -> list:
        raise NotImplementedError

    def _open_editor(self, item=None):
        raise NotImplementedError

    def refresh(self) -> None:
        raise NotImplementedError

    def _selected_index(self) -> int:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._get_items()):
            return -1
        return row

    def _on_view_3d(self) -> None:
        items = self._get_items()
        if not items:
            QMessageBox.information(self, "แจ้งเตือน", "ยังไม่มีรายการชิ้นส่วนสำหรับแสดงเหล็กเสริม 3 มิติ")
            return
        idx = self._selected_index()
        if idx < 0:
            idx = 0
        from ..engines.rebar_3d import build_rebar_3d_model
        from .rebar_3d_viewer import Rebar3DInspectorDialog

        model = build_rebar_3d_model(items[idx], self.project.settings)
        dlg = Rebar3DInspectorDialog(model, self)
        dlg.exec()

    def _on_add(self) -> None:
        new_item = self._open_editor(None)
        if new_item is not None:
            self._get_items().append(new_item)
            self.refresh()
            self.data_changed.emit()

    def _on_edit(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            QMessageBox.information(self, "แจ้งเตือน", "กรุณาเลือกรายการที่ต้องการแก้ไข")
            return
        items = self._get_items()
        updated = self._open_editor(items[idx])
        if updated is not None:
            items[idx] = updated
            self.refresh()
            self.data_changed.emit()

    def _on_duplicate(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            return
        items = self._get_items()
        cloned = deepcopy(items[idx])
        if hasattr(cloned, "code"):
            cloned.code = f"{cloned.code}-copy"
        items.insert(idx + 1, cloned)
        self.refresh()
        self.data_changed.emit()

    def _on_delete(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            return
        reply = QMessageBox.question(
            self,
            "ยืนยันการลบ",
            "ต้องการลบรายการที่เลือกใช่หรือไม่?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._get_items().pop(idx)
            self.refresh()
            self.data_changed.emit()


# =============================================================================
# 1. Footing / Pile / Earthwork Dialog & Tab
# =============================================================================
class FootingDialog(QDialog):
    def __init__(self, project: Project, item: Optional[FootingItem] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ข้อมูลฐานราก / เสาเข็ม / งานดิน")
        self.setMinimumWidth(520)
        it = deepcopy(item) if item else FootingItem()
        rebar_names = list(project.settings.rebar_specs.keys())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_code = QLineEdit(it.code)
        self.ed_desc = QLineEdit(it.description)
        self.sp_count = _ispin(it.count, 1, 9999)
        self.sp_w = _dspin(it.width_m, 0.1, 50.0, 2, 0.1)
        self.sp_l = _dspin(it.length_m, 0.1, 50.0, 2, 0.1)
        self.sp_t = _dspin(it.thickness_m, 0.1, 5.0, 2, 0.05)
        self.sp_ex_depth = _dspin(it.excav_depth_m, 0.0, 20.0, 2, 0.1)
        self.sp_ex_ws = _dspin(it.excav_working_space_m, 0.0, 5.0, 2, 0.05)
        self.sp_lean = _dspin(it.lean_thick_m, 0.0, 1.0, 2, 0.05)
        self.sp_sand = _dspin(it.sand_thick_m, 0.0, 1.0, 2, 0.05)

        form.addRow("รหัสฐานราก (เช่น F1):", self.ed_code)
        form.addRow("คำอธิบาย:", self.ed_desc)
        form.addRow("จำนวนฐานราก (ฐาน):", self.sp_count)

        dim_row = QHBoxLayout()
        dim_row.addWidget(QLabel("กว้าง (ม.):"))
        dim_row.addWidget(self.sp_w)
        dim_row.addWidget(QLabel("ยาว (ม.):"))
        dim_row.addWidget(self.sp_l)
        dim_row.addWidget(QLabel("หนา (ม.):"))
        dim_row.addWidget(self.sp_t)
        form.addRow("มิติฐานราก:", dim_row)

        ex_row = QHBoxLayout()
        ex_row.addWidget(QLabel("ลึกขุด (ม.):"))
        ex_row.addWidget(self.sp_ex_depth)
        ex_row.addWidget(QLabel("เผื่อข้าง (ม.):"))
        ex_row.addWidget(self.sp_ex_ws)
        ex_row.addWidget(QLabel("ลีน:"))
        ex_row.addWidget(self.sp_lean)
        ex_row.addWidget(QLabel("ทราย:"))
        ex_row.addWidget(self.sp_sand)
        form.addRow("งานดินและรองพื้น:", ex_row)
        layout.addLayout(form)

        # Pile group
        grp_pile = QGroupBox("งานเสาเข็ม")
        p_grid = QGridLayout(grp_pile)
        self.chk_pile = QCheckBox("มีเสาเข็ม")
        self.chk_pile.setChecked(it.pile_enabled)
        self.cb_pile_type = _combo(list(PILE_PRICE_KEYS.keys()), it.pile_type)
        self.sp_pile_cnt = _ispin(it.pile_count_per_footing, 1, 50)
        self.sp_pile_len = _dspin(it.pile_length_m, 1.0, 100.0, 1, 1.0)
        p_grid.addWidget(self.chk_pile, 0, 0)
        p_grid.addWidget(QLabel("ชนิดเสาเข็ม:"), 0, 1)
        p_grid.addWidget(self.cb_pile_type, 0, 2)
        p_grid.addWidget(QLabel("จำนวนต้น/ฐาน:"), 1, 0)
        p_grid.addWidget(self.sp_pile_cnt, 1, 1)
        p_grid.addWidget(QLabel("ความยาว (ม./ต้น):"), 1, 2)
        p_grid.addWidget(self.sp_pile_len, 1, 3)
        layout.addWidget(grp_pile)

        # Rebar group
        grp_rb = QGroupBox("เหล็กตะแกรงฐานราก")
        r_grid = QGridLayout(grp_rb)
        self.cb_rx = _combo(rebar_names, it.rebar_x_size)
        self.sp_rx_sp = _dspin(it.rebar_x_spacing_m, 0.05, 1.0, 2, 0.025)
        self.cb_ry = _combo(rebar_names, it.rebar_y_size)
        self.sp_ry_sp = _dspin(it.rebar_y_spacing_m, 0.05, 1.0, 2, 0.025)
        self.sp_layers = _ispin(it.rebar_layers, 1, 2)
        self.sp_cover = _dspin(it.concrete_cover_m, 0.02, 0.15, 3, 0.005)
        r_grid.addWidget(QLabel("เหล็กแกน X:"), 0, 0)
        r_grid.addWidget(self.cb_rx, 0, 1)
        r_grid.addWidget(QLabel("ระยะเรียง @ (ม.):"), 0, 2)
        r_grid.addWidget(self.sp_rx_sp, 0, 3)
        r_grid.addWidget(QLabel("เหล็กแกน Y:"), 1, 0)
        r_grid.addWidget(self.cb_ry, 1, 1)
        r_grid.addWidget(QLabel("ระยะเรียง @ (ม.):"), 1, 2)
        r_grid.addWidget(self.sp_ry_sp, 1, 3)
        r_grid.addWidget(QLabel("จำนวนชั้นตะแกรง:"), 2, 0)
        r_grid.addWidget(self.sp_layers, 2, 1)
        r_grid.addWidget(QLabel("ระยะหุ้มคอนกรีต (ม.):"), 2, 2)
        r_grid.addWidget(self.sp_cover, 2, 3)
        layout.addWidget(grp_rb)

        self.ed_notes = QLineEdit(it.notes)
        note_form = QFormLayout()
        note_form.addRow("หมายเหตุ:", self.ed_notes)
        layout.addLayout(note_form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._orig = it

    def get_item(self) -> FootingItem:
        it = self._orig
        it.code = self.ed_code.text().strip() or "F1"
        it.description = self.ed_desc.text().strip()
        it.count = self.sp_count.value()
        it.width_m = self.sp_w.value()
        it.length_m = self.sp_l.value()
        it.thickness_m = self.sp_t.value()
        it.excav_depth_m = self.sp_ex_depth.value()
        it.excav_working_space_m = self.sp_ex_ws.value()
        it.lean_thick_m = self.sp_lean.value()
        it.sand_thick_m = self.sp_sand.value()
        it.pile_enabled = self.chk_pile.isChecked()
        it.pile_type = self.cb_pile_type.currentText()
        it.pile_count_per_footing = self.sp_pile_cnt.value()
        it.pile_length_m = self.sp_pile_len.value()
        it.rebar_x_size = self.cb_rx.currentText()
        it.rebar_x_spacing_m = self.sp_rx_sp.value()
        it.rebar_y_size = self.cb_ry.currentText()
        it.rebar_y_spacing_m = self.sp_ry_sp.value()
        it.rebar_layers = self.sp_layers.value()
        it.concrete_cover_m = self.sp_cover.value()
        it.notes = self.ed_notes.text().strip()
        return it


class FootingTab(BaseElementTab):
    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(
            project,
            [
                "รหัส",
                "รายการ",
                "จำนวน",
                "ขนาด (ก×ย×ห ม.)",
                "เสาเข็ม",
                "เหล็กตะแกรง",
                "ดินขุด (ลบ.ม.)",
                "คอนกรีต (ลบ.ม.)",
                "ไม้แบบ (ตร.ม.)",
                "เหล็กสุทธิ (กก.)",
            ],
            "หมวดฐานราก เสาเข็ม และงานดิน (Footing & Earthwork)",
            parent,
        )
        self.refresh()

    def _get_items(self) -> list:
        return self.project.footings

    def _open_editor(self, item=None):
        dlg = FootingDialog(self.project, item, self)
        return dlg.get_item() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def refresh(self) -> None:
        items = self.project.footings
        self.table.setRowCount(len(items))
        tot_exc, tot_conc, tot_fw, tot_rb, tot_piles = 0.0, 0.0, 0.0, 0.0, 0
        for row, it in enumerate(items):
            res = calculate_footing(it, self.project.settings)
            tot_exc += res.excavation_m3
            tot_conc += res.concrete_m3
            tot_fw += res.formwork_m2
            tot_rb += res.total_rebar_net_kg
            tot_piles += res.pile_count_total

            pile_txt = (
                f"{it.pile_type} ({res.pile_count_total} ต้น / {res.pile_length_total_m:.0f} ม.)"
                if it.pile_enabled
                else "ฐานรากแผ่"
            )
            rb_txt = f"{it.rebar_x_size}@{it.rebar_x_spacing_m:.2f} / {it.rebar_y_size}@{it.rebar_y_spacing_m:.2f} ({it.rebar_layers} ชั้น)"
            vals = [
                (it.code, False),
                (it.description, False),
                (str(it.count), True),
                (f"{it.width_m:.2f}×{it.length_m:.2f}×{it.thickness_m:.2f}", False),
                (pile_txt, False),
                (rb_txt, False),
                (f"{res.excavation_m3:,.2f}", True),
                (f"{res.concrete_m3:,.3f}", True),
                (f"{res.formwork_m2:,.2f}", True),
                (f"{res.total_rebar_net_kg:,.1f}", True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                self.table.setItem(row, col, _item_cell(txt, ralign))

        self.summary_label.setText(
            f"รวมฐานราก {len(items)} แบบ  |  เสาเข็มรวม {tot_piles} ต้น  |  "
            f"ดินขุด {tot_exc:,.2f} ลบ.ม.  |  คอนกรีตสุทธิ {tot_conc:,.3f} ลบ.ม.  |  "
            f"ไม้แบบสุทธิ {tot_fw:,.2f} ตร.ม.  |  เหล็กเสริมสุทธิ {tot_rb:,.1f} กก."
        )


# =============================================================================
# 2. Column & Pedestal Dialog & Tab
# =============================================================================
class ColumnDialog(QDialog):
    def __init__(self, project: Project, item: Optional[ColumnItem] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ข้อมูลเสา / ตอม่อ คสล.")
        self.setMinimumWidth(500)
        it = deepcopy(item) if item else ColumnItem()
        rebar_names = list(project.settings.rebar_specs.keys())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_code = QLineEdit(it.code)
        self.ed_floor = QLineEdit(it.floor_level)
        self.ed_desc = QLineEdit(it.description)
        self.sp_count = _ispin(it.count, 1, 9999)
        self.sp_w = _dspin(it.width_m, 0.1, 5.0, 2, 0.05)
        self.sp_d = _dspin(it.depth_m, 0.1, 5.0, 2, 0.05)
        self.sp_h = _dspin(it.height_m, 0.1, 30.0, 2, 0.1)

        form.addRow("รหัสเสา (เช่น C1):", self.ed_code)
        form.addRow("ชั้น/ระดับ (เช่น ตอม่อ, ชั้น 1):", self.ed_floor)
        form.addRow("คำอธิบาย:", self.ed_desc)
        form.addRow("จำนวนต้น:", self.sp_count)

        dim = QHBoxLayout()
        dim.addWidget(QLabel("กว้าง b (ม.):"))
        dim.addWidget(self.sp_w)
        dim.addWidget(QLabel("ลึก h (ม.):"))
        dim.addWidget(self.sp_d)
        dim.addWidget(QLabel("ความสูง H (ม.):"))
        dim.addWidget(self.sp_h)
        form.addRow("มิติหน้าตัดและความสูง:", dim)
        layout.addLayout(form)

        grp = QGroupBox("การเสริมเหล็กเสา")
        g = QGridLayout(grp)
        self.cb_m1 = _combo(rebar_names, it.main_bar_size)
        self.sp_m1 = _ispin(it.main_bar_count, 0, 40)
        self.cb_m2 = _combo([""] + rebar_names, it.main_bar2_size)
        self.sp_m2 = _ispin(it.main_bar2_count, 0, 40)
        self.cb_st = _combo(rebar_names, it.stirrup_size)
        self.sp_st = _dspin(it.stirrup_spacing_m, 0.05, 0.50, 2, 0.025)
        self.chk_inner = QCheckBox("มีเหล็กปลอกเดี่ยว/รัดกลาง")
        self.chk_inner.setChecked(it.has_inner_tie)
        self.chk_lap = QCheckBox("เผื่อระยะทาบเหล็กยืน (40d)")
        self.chk_lap.setChecked(it.include_lap_splice)
        self.chk_dowel = QCheckBox("งอขอเหล็กตอม่อลงฐานราก")
        self.chk_dowel.setChecked(it.include_footing_dowel)
        self.sp_dowel = _dspin(it.dowel_hook_m, 0.0, 2.0, 2, 0.05)

        g.addWidget(QLabel("เหล็กยืนชุด 1:"), 0, 0)
        g.addWidget(self.cb_m1, 0, 1)
        g.addWidget(QLabel("จำนวนเส้น:"), 0, 2)
        g.addWidget(self.sp_m1, 0, 3)
        g.addWidget(QLabel("เหล็กยืนชุด 2 (ถ้ามี):"), 1, 0)
        g.addWidget(self.cb_m2, 1, 1)
        g.addWidget(QLabel("จำนวนเส้น:"), 1, 2)
        g.addWidget(self.sp_m2, 1, 3)
        g.addWidget(QLabel("เหล็กปลอก:"), 2, 0)
        g.addWidget(self.cb_st, 2, 1)
        g.addWidget(QLabel("ระยะเรียง @ (ม.):"), 2, 2)
        g.addWidget(self.sp_st, 2, 3)
        g.addWidget(self.chk_inner, 3, 0, 1, 2)
        g.addWidget(self.chk_lap, 3, 2, 1, 2)
        g.addWidget(self.chk_dowel, 4, 0, 1, 2)
        g.addWidget(QLabel("ความยาวงอขอ (ม.):"), 4, 2)
        g.addWidget(self.sp_dowel, 4, 3)
        layout.addWidget(grp)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._orig = it

    def get_item(self) -> ColumnItem:
        it = self._orig
        it.code = self.ed_code.text().strip() or "C1"
        it.floor_level = self.ed_floor.text().strip()
        it.description = self.ed_desc.text().strip()
        it.count = self.sp_count.value()
        it.width_m = self.sp_w.value()
        it.depth_m = self.sp_d.value()
        it.height_m = self.sp_h.value()
        it.main_bar_size = self.cb_m1.currentText()
        it.main_bar_count = self.sp_m1.value()
        it.main_bar2_size = self.cb_m2.currentText()
        it.main_bar2_count = self.sp_m2.value()
        it.stirrup_size = self.cb_st.currentText()
        it.stirrup_spacing_m = self.sp_st.value()
        it.has_inner_tie = self.chk_inner.isChecked()
        it.include_lap_splice = self.chk_lap.isChecked()
        it.include_footing_dowel = self.chk_dowel.isChecked()
        it.dowel_hook_m = self.sp_dowel.value()
        return it


class ColumnTab(BaseElementTab):
    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(
            project,
            [
                "รหัส",
                "ชั้น/ระดับ",
                "รายการ",
                "จำนวน",
                "หน้าตัด (ม.)",
                "สูง (ม.)",
                "เหล็กยืน",
                "เหล็กปลอก",
                "คอนกรีต (ลบ.ม.)",
                "ไม้แบบ (ตร.ม.)",
                "เหล็กสุทธิ (กก.)",
            ],
            "หมวดเสา และ ตอม่อ คสล. (Column & Pedestal)",
            parent,
        )
        self.refresh()

    def _get_items(self) -> list:
        return self.project.columns

    def _open_editor(self, item=None):
        dlg = ColumnDialog(self.project, item, self)
        return dlg.get_item() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def refresh(self) -> None:
        items = self.project.columns
        self.table.setRowCount(len(items))
        tot_conc, tot_fw, tot_rb, tot_cnt = 0.0, 0.0, 0.0, 0
        for row, it in enumerate(items):
            res = calculate_column(it, self.project.settings)
            tot_conc += res.concrete_m3
            tot_fw += res.formwork_m2
            tot_rb += res.total_rebar_net_kg
            tot_cnt += it.count
            main_txt = f"{it.main_bar_count}-{it.main_bar_size}"
            if it.main_bar2_size and it.main_bar2_count > 0:
                main_txt += f" + {it.main_bar2_count}-{it.main_bar2_size}"
            vals = [
                (it.code, False),
                (it.floor_level, False),
                (it.description, False),
                (str(it.count), True),
                (f"{it.width_m:.2f}×{it.depth_m:.2f}", False),
                (f"{it.height_m:.2f}", True),
                (main_txt, False),
                (f"{it.stirrup_size}@{it.stirrup_spacing_m:.2f}", False),
                (f"{res.concrete_m3:,.3f}", True),
                (f"{res.formwork_m2:,.2f}", True),
                (f"{res.total_rebar_net_kg:,.1f}", True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                self.table.setItem(row, col, _item_cell(txt, ralign))

        self.summary_label.setText(
            f"รวมเสาทั้งหมด {tot_cnt} ต้น  |  คอนกรีตสุทธิ {tot_conc:,.3f} ลบ.ม.  |  "
            f"ไม้แบบสุทธิ {tot_fw:,.2f} ตร.ม.  |  เหล็กเสริมสุทธิ {tot_rb:,.1f} กก."
        )


# =============================================================================
# 3. RC Beam Dialog & Tab
# =============================================================================
class BeamDialog(QDialog):
    def __init__(self, project: Project, item: Optional[BeamItem] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ข้อมูลคาน คสล. (RC Beam)")
        self.setMinimumWidth(540)
        it = deepcopy(item) if item else BeamItem()
        rebar_names = list(project.settings.rebar_specs.keys())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_code = QLineEdit(it.code)
        self.ed_floor = QLineEdit(it.floor_level)
        self.ed_desc = QLineEdit(it.description)
        self.sp_count = _ispin(it.count, 1, 9999)
        self.sp_w = _dspin(it.width_m, 0.1, 3.0, 2, 0.05)
        self.sp_d = _dspin(it.depth_m, 0.1, 3.0, 2, 0.05)
        self.sp_l = _dspin(it.length_m, 0.1, 5000.0, 2, 0.5)
        self.chk_bot_fw = QCheckBox("คิดไม้แบบท้องคาน (ปิดสำหรับคานคอดินเทบนดิน)")
        self.chk_bot_fw.setChecked(it.include_bottom_formwork)

        form.addRow("รหัสคาน (เช่น B1, GB1):", self.ed_code)
        form.addRow("ชั้น/ระดับ:", self.ed_floor)
        form.addRow("คำอธิบาย:", self.ed_desc)
        form.addRow("จำนวนคาน (× N คาน):", self.sp_count)

        dim = QHBoxLayout()
        dim.addWidget(QLabel("กว้าง b (ม.):"))
        dim.addWidget(self.sp_w)
        dim.addWidget(QLabel("ลึก h (ม.):"))
        dim.addWidget(self.sp_d)
        dim.addWidget(QLabel("ความยาว/1 คาน L (ม.):"))
        dim.addWidget(self.sp_l)
        form.addRow("มิติคาน (ต่อ 1 คาน):", dim)
        form.addRow("", self.chk_bot_fw)
        layout.addLayout(form)

        grp = QGroupBox("การเสริมเหล็กคาน")
        g = QGridLayout(grp)
        self.cb_top = _combo(rebar_names, it.top_bar_size)
        self.sp_top = _ispin(it.top_bar_count, 0, 20)
        self.cb_bot = _combo(rebar_names, it.bot_bar_size)
        self.sp_bot = _ispin(it.bot_bar_count, 0, 20)
        self.cb_etop = _combo([""] + rebar_names, it.extra_top_size)
        self.sp_etop = _ispin(it.extra_top_count, 0, 20)
        self.sp_etop_r = _dspin(it.extra_top_ratio, 0.0, 1.0, 2, 0.05)
        self.cb_ebot = _combo([""] + rebar_names, it.extra_bot_size)
        self.sp_ebot = _ispin(it.extra_bot_count, 0, 20)
        self.sp_ebot_r = _dspin(it.extra_bot_ratio, 0.0, 1.0, 2, 0.05)
        self.cb_st = _combo(rebar_names, it.stirrup_size)
        self.sp_st = _dspin(it.stirrup_spacing_m, 0.05, 0.50, 2, 0.025)

        g.addWidget(QLabel("เหล็กบนตลอดแนว:"), 0, 0)
        g.addWidget(self.cb_top, 0, 1)
        g.addWidget(QLabel("จำนวน:"), 0, 2)
        g.addWidget(self.sp_top, 0, 3)

        g.addWidget(QLabel("เหล็กล่างตลอดแนว:"), 1, 0)
        g.addWidget(self.cb_bot, 1, 1)
        g.addWidget(QLabel("จำนวน:"), 1, 2)
        g.addWidget(self.sp_bot, 1, 3)

        g.addWidget(QLabel("เหล็กเสริมพิเศษบน:"), 2, 0)
        g.addWidget(self.cb_etop, 2, 1)
        g.addWidget(QLabel("จำนวน / สัดส่วน L:"), 2, 2)
        row_et = QHBoxLayout()
        row_et.addWidget(self.sp_etop)
        row_et.addWidget(self.sp_etop_r)
        g.addLayout(row_et, 2, 3)

        g.addWidget(QLabel("เหล็กเสริมพิเศษล่าง:"), 3, 0)
        g.addWidget(self.cb_ebot, 3, 1)
        g.addWidget(QLabel("จำนวน / สัดส่วน L:"), 3, 2)
        row_eb = QHBoxLayout()
        row_eb.addWidget(self.sp_ebot)
        row_eb.addWidget(self.sp_ebot_r)
        g.addLayout(row_eb, 3, 3)

        g.addWidget(QLabel("เหล็กปลอก:"), 4, 0)
        g.addWidget(self.cb_st, 4, 1)
        g.addWidget(QLabel("ระยะเรียง @ (ม.):"), 4, 2)
        g.addWidget(self.sp_st, 4, 3)
        layout.addWidget(grp)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._orig = it

    def get_item(self) -> BeamItem:
        it = self._orig
        it.code = self.ed_code.text().strip() or "B1"
        it.floor_level = self.ed_floor.text().strip()
        it.description = self.ed_desc.text().strip()
        it.count = self.sp_count.value()
        it.width_m = self.sp_w.value()
        it.depth_m = self.sp_d.value()
        it.length_m = self.sp_l.value()
        it.include_bottom_formwork = self.chk_bot_fw.isChecked()
        it.top_bar_size = self.cb_top.currentText()
        it.top_bar_count = self.sp_top.value()
        it.bot_bar_size = self.cb_bot.currentText()
        it.bot_bar_count = self.sp_bot.value()
        it.extra_top_size = self.cb_etop.currentText()
        it.extra_top_count = self.sp_etop.value()
        it.extra_top_ratio = self.sp_etop_r.value()
        it.extra_bot_size = self.cb_ebot.currentText()
        it.extra_bot_count = self.sp_ebot.value()
        it.extra_bot_ratio = self.sp_ebot_r.value()
        it.stirrup_size = self.cb_st.currentText()
        it.stirrup_spacing_m = self.sp_st.value()
        return it


class BeamTab(BaseElementTab):
    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(
            project,
            [
                "รหัส",
                "ชั้น",
                "รายการ",
                "หน้าตัด (ม.)",
                "ยาว/1 คาน × จำนวน = รวม",
                "เหล็กบน/ล่าง",
                "เหล็กปลอก",
                "คอนกรีต (1 คาน → รวม ลบ.ม.)",
                "ไม้แบบ (1 คาน → รวม ตร.ม.)",
                "เหล็กสุทธิ (1 คาน → รวม กก.)",
            ],
            "หมวดคาน คสล. (RC Beam — คิดแยกทีละ 1 คาน แล้วคูณจำนวนคาน)",
            parent,
        )
        self.refresh()

    def _get_items(self) -> list:
        return self.project.beams

    def _open_editor(self, item=None):
        dlg = BeamDialog(self.project, item, self)
        return dlg.get_item() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def refresh(self) -> None:
        items = self.project.beams
        self.table.setRowCount(len(items))
        tot_len, tot_conc, tot_fw, tot_rb, tot_cnt = 0.0, 0.0, 0.0, 0.0, 0
        for row, it in enumerate(items):
            res = calculate_beam(it, self.project.settings)
            n = max(1, int(it.count))
            tot_cnt += n
            tot_len += res.total_length_m
            tot_conc += res.concrete_m3
            tot_fw += res.formwork_m2
            tot_rb += res.total_rebar_net_kg
            bar_txt = f"บน {it.top_bar_count}-{it.top_bar_size} / ล่าง {it.bot_bar_count}-{it.bot_bar_size}"
            if it.extra_top_count > 0:
                bar_txt += f" (+บน {it.extra_top_count}-{it.extra_top_size})"
            vals = [
                (it.code, False),
                (it.floor_level, False),
                (it.description, False),
                (f"{it.width_m:.2f}×{it.depth_m:.2f}", False),
                (f"{it.length_m:.2f} ม. × {n} = {res.total_length_m:,.2f} ม.", False),
                (bar_txt, False),
                (f"{it.stirrup_size}@{it.stirrup_spacing_m:.2f}", False),
                (f"{res.concrete_m3 / n:.3f} × {n} = {res.concrete_m3:,.3f}", True),
                (f"{res.formwork_m2 / n:.2f} × {n} = {res.formwork_m2:,.2f}", True),
                (f"{res.total_rebar_net_kg / n:.1f} × {n} = {res.total_rebar_net_kg:,.1f}", True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                self.table.setItem(row, col, _item_cell(txt, ralign))

        self.summary_label.setText(
            f"รวมคาน {tot_cnt} คาน (ยาวรวม {tot_len:,.2f} ม.)  |  คอนกรีตสุทธิ {tot_conc:,.3f} ลบ.ม.  |  "
            f"ไม้แบบสุทธิ {tot_fw:,.2f} ตร.ม.  |  เหล็กเสริมสุทธิ {tot_rb:,.1f} กก."
        )


# =============================================================================
# 4. Slab & Stair Dialogs & Combined Tab
# =============================================================================
class SlabDialog(QDialog):
    def __init__(self, project: Project, item: Optional[SlabItem] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ข้อมูลพื้น คสล. / พื้นสำเร็จรูป")
        self.setMinimumWidth(520)
        it = deepcopy(item) if item else SlabItem()
        rebar_names = list(project.settings.rebar_specs.keys())
        wm_names = list(project.settings.wiremesh_specs.keys())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_code = QLineEdit(it.code)
        self.ed_floor = QLineEdit(it.floor_level)
        self.ed_desc = QLineEdit(it.description)
        self.cb_type = QComboBox()
        self.cb_type.addItem("พื้น คสล. หล่อในที่ (Cast-in-place)", "cast_in_place")
        self.cb_type.addItem("พื้นแผ่นสำเร็จรูป + เททับหน้า (Precast Plank)", "precast_plank")
        self.cb_type.setCurrentIndex(0 if it.slab_type == "cast_in_place" else 1)

        self.sp_count = _ispin(it.count, 1, 999)
        self.sp_w = _dspin(it.width_m, 0.0, 200.0, 2, 0.5)
        self.sp_l = _dspin(it.length_m, 0.0, 200.0, 2, 0.5)
        self.sp_area_ovr = _dspin(it.area_override_m2, 0.0, 50000.0, 2, 1.0)
        self.sp_t = _dspin(it.thickness_m, 0.05, 1.0, 2, 0.01)

        form.addRow("รหัสพื้น (เช่น S1, PS1):", self.ed_code)
        form.addRow("ชั้น:", self.ed_floor)
        form.addRow("คำอธิบาย:", self.ed_desc)
        form.addRow("ประเภทพื้น:", self.cb_type)
        form.addRow("จำนวนแผง/ชุด:", self.sp_count)

        dim = QHBoxLayout()
        dim.addWidget(QLabel("กว้าง (ม.):"))
        dim.addWidget(self.sp_w)
        dim.addWidget(QLabel("ยาว (ม.):"))
        dim.addWidget(self.sp_l)
        dim.addWidget(QLabel("หนา (ม.):"))
        dim.addWidget(self.sp_t)
        form.addRow("ขนาดพื้น:", dim)
        form.addRow("หรือระบุพื้นที่ตรง (ตร.ม., 0=คำนวณจาก ก×ย):", self.sp_area_ovr)
        layout.addLayout(form)

        # Cast-in-place options
        self.grp_cip = QGroupBox("รายละเอียดพื้นหล่อในที่")
        gc = QGridLayout(self.grp_cip)
        self.cb_rx = _combo(rebar_names, it.rebar_x_size)
        self.sp_rx = _dspin(it.rebar_x_spacing_m, 0.05, 0.50, 2, 0.025)
        self.cb_ry = _combo(rebar_names, it.rebar_y_size)
        self.sp_ry = _dspin(it.rebar_y_spacing_m, 0.05, 0.50, 2, 0.025)
        self.sp_layers = _ispin(it.rebar_layers, 1, 2)
        self.chk_bot_fw = QCheckBox("คิดไม้แบบท้องพื้น (ปิดสำหรับพื้นวางบนดิน)")
        self.chk_bot_fw.setChecked(it.include_bottom_formwork)
        gc.addWidget(QLabel("เหล็กแกน X:"), 0, 0)
        gc.addWidget(self.cb_rx, 0, 1)
        gc.addWidget(QLabel("@ (ม.):"), 0, 2)
        gc.addWidget(self.sp_rx, 0, 3)
        gc.addWidget(QLabel("เหล็กแกน Y:"), 1, 0)
        gc.addWidget(self.cb_ry, 1, 1)
        gc.addWidget(QLabel("@ (ม.):"), 1, 2)
        gc.addWidget(self.sp_ry, 1, 3)
        gc.addWidget(QLabel("จำนวนชั้นเหล็ก (1=เดี่ยว, 2=บน-ล่าง):"), 2, 0, 1, 2)
        gc.addWidget(self.sp_layers, 2, 2)
        gc.addWidget(self.chk_bot_fw, 3, 0, 1, 4)
        layout.addWidget(self.grp_cip)

        # Precast plank options
        self.grp_pre = QGroupBox("รายละเอียดพื้นแผ่นสำเร็จรูป")
        gp = QFormLayout(self.grp_pre)
        self.sp_top_t = _dspin(it.topping_thick_m, 0.03, 0.30, 2, 0.01)
        self.cb_wm = _combo(wm_names, it.wiremesh_type)
        gp.addRow("ความหนาคอนกรีตเททับหน้า Topping (ม.):", self.sp_top_t)
        gp.addRow("ตะแกรงเหล็กไวร์เมชกันร้าว:", self.cb_wm)
        layout.addWidget(self.grp_pre)

        self.cb_type.currentIndexChanged.connect(self._toggle_groups)
        self._toggle_groups()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._orig = it

    def _toggle_groups(self) -> None:
        is_cip = self.cb_type.currentData() == "cast_in_place"
        self.grp_cip.setVisible(is_cip)
        self.grp_pre.setVisible(not is_cip)

    def get_item(self) -> SlabItem:
        it = self._orig
        it.code = self.ed_code.text().strip() or "S1"
        it.floor_level = self.ed_floor.text().strip()
        it.description = self.ed_desc.text().strip()
        it.slab_type = self.cb_type.currentData()
        it.count = self.sp_count.value()
        it.width_m = self.sp_w.value()
        it.length_m = self.sp_l.value()
        it.area_override_m2 = self.sp_area_ovr.value()
        it.thickness_m = self.sp_t.value()
        it.rebar_x_size = self.cb_rx.currentText()
        it.rebar_x_spacing_m = self.sp_rx.value()
        it.rebar_y_size = self.cb_ry.currentText()
        it.rebar_y_spacing_m = self.sp_ry.value()
        it.rebar_layers = self.sp_layers.value()
        it.include_bottom_formwork = self.chk_bot_fw.isChecked()
        it.topping_thick_m = self.sp_top_t.value()
        it.wiremesh_type = self.cb_wm.currentText()
        return it


class SlabSubTab(BaseElementTab):
    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(
            project,
            [
                "รหัส",
                "ชั้น",
                "รายการ",
                "ประเภท",
                "พื้นที่รวม (ตร.ม.)",
                "คอนกรีต (ลบ.ม.)",
                "ไม้แบบ (ตร.ม.)",
                "แผ่นพื้น/ไวร์เมช (ตร.ม.)",
                "เหล็กเสริมสุทธิ (กก.)",
            ],
            "งานพื้น คสล. หล่อในที่ และ พื้นแผ่นสำเร็จรูป (Slab)",
            parent,
        )
        self.refresh()

    def _get_items(self) -> list:
        return self.project.slabs

    def _open_editor(self, item=None):
        dlg = SlabDialog(self.project, item, self)
        return dlg.get_item() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def refresh(self) -> None:
        items = self.project.slabs
        self.table.setRowCount(len(items))
        tot_area, tot_conc, tot_fw, tot_plank, tot_rb = 0.0, 0.0, 0.0, 0.0, 0.0
        for row, it in enumerate(items):
            res = calculate_slab(it, self.project.settings)
            tot_area += res.total_area_m2
            tot_conc += res.concrete_m3
            tot_fw += res.formwork_m2
            tot_plank += res.precast_plank_m2
            tot_rb += res.total_rebar_net_kg
            t_label = "พื้นสำเร็จรูป" if it.slab_type == "precast_plank" else "หล่อในที่"
            vals = [
                (it.code, False),
                (it.floor_level, False),
                (it.description, False),
                (t_label, False),
                (f"{res.total_area_m2:,.2f}", True),
                (f"{res.concrete_m3:,.3f}", True),
                (f"{res.formwork_m2:,.2f}", True),
                (f"{res.precast_plank_m2:,.2f}" if res.precast_plank_m2 > 0 else "-", True),
                (f"{res.total_rebar_net_kg:,.1f}", True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                self.table.setItem(row, col, _item_cell(txt, ralign))

        self.summary_label.setText(
            f"พื้นที่พื้นรวม {tot_area:,.2f} ตร.ม. (แผ่นพื้น {tot_plank:,.2f} ตร.ม.)  |  "
            f"คอนกรีตสุทธิ {tot_conc:,.3f} ลบ.ม.  |  ไม้แบบสุทธิ {tot_fw:,.2f} ตร.ม.  |  เหล็กสุทธิ {tot_rb:,.1f} กก."
        )


class StairDialog(QDialog):
    def __init__(self, project: Project, item: Optional[StairItem] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ข้อมูลบันได คสล. (RC Stair)")
        self.setMinimumWidth(480)
        it = deepcopy(item) if item else StairItem()
        rebar_names = list(project.settings.rebar_specs.keys())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_code = QLineEdit(it.code)
        self.ed_desc = QLineEdit(it.description)
        self.sp_count = _ispin(it.count, 1, 99)
        self.sp_w = _dspin(it.stair_width_m, 0.5, 10.0, 2, 0.1)
        self.sp_run = _dspin(it.flight_run_m, 0.5, 20.0, 2, 0.1)
        self.sp_rise = _dspin(it.flight_rise_m, 0.5, 15.0, 2, 0.1)
        self.sp_waist = _dspin(it.waist_thick_m, 0.10, 0.50, 2, 0.01)
        self.sp_risers = _ispin(it.num_risers, 2, 100)
        self.sp_land_a = _dspin(it.landing_area_m2, 0.0, 100.0, 2, 0.2)
        self.sp_land_t = _dspin(it.landing_thick_m, 0.10, 0.50, 2, 0.01)
        self.cb_main = _combo(rebar_names, it.main_bar_size)
        self.sp_main_sp = _dspin(it.main_bar_spacing_m, 0.05, 0.40, 2, 0.025)
        self.cb_dist = _combo(rebar_names, it.dist_bar_size)
        self.sp_dist_sp = _dspin(it.dist_bar_spacing_m, 0.05, 0.40, 2, 0.025)
        self.chk_dbl = QCheckBox("เสริมเหล็ก 2 ชั้น (บน-ล่าง)")
        self.chk_dbl.setChecked(it.double_layer)

        form.addRow("รหัสบันได:", self.ed_code)
        form.addRow("คำอธิบาย:", self.ed_desc)
        form.addRow("จำนวนชุด:", self.sp_count)
        form.addRow("ความกว้างบันได (ม.):", self.sp_w)
        form.addRow("ระยะนอนแม่บันได Run (ม.):", self.sp_run)
        form.addRow("ความสูงบันได Rise (ม.):", self.sp_rise)
        form.addRow("ความหนาท้องบันได Waist (ม.):", self.sp_waist)
        form.addRow("จำนวนขั้นบันได (ขั้น):", self.sp_risers)
        form.addRow("พื้นที่ชานพัก (ตร.ม.):", self.sp_land_a)
        form.addRow("ความหนาพื้นชานพัก (ม.):", self.sp_land_t)

        rb_m = QHBoxLayout()
        rb_m.addWidget(self.cb_main)
        rb_m.addWidget(QLabel("@ (ม.):"))
        rb_m.addWidget(self.sp_main_sp)
        form.addRow("เหล็กหลักตามแนวเอียง:", rb_m)

        rb_d = QHBoxLayout()
        rb_d.addWidget(self.cb_dist)
        rb_d.addWidget(QLabel("@ (ม.):"))
        rb_d.addWidget(self.sp_dist_sp)
        form.addRow("เหล็กกันร้าวตามขวาง:", rb_d)
        form.addRow("", self.chk_dbl)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._orig = it

    def get_item(self) -> StairItem:
        it = self._orig
        it.code = self.ed_code.text().strip() or "ST1"
        it.description = self.ed_desc.text().strip()
        it.count = self.sp_count.value()
        it.stair_width_m = self.sp_w.value()
        it.flight_run_m = self.sp_run.value()
        it.flight_rise_m = self.sp_rise.value()
        it.waist_thick_m = self.sp_waist.value()
        it.num_risers = self.sp_risers.value()
        it.landing_area_m2 = self.sp_land_a.value()
        it.landing_thick_m = self.sp_land_t.value()
        it.main_bar_size = self.cb_main.currentText()
        it.main_bar_spacing_m = self.sp_main_sp.value()
        it.dist_bar_size = self.cb_dist.currentText()
        it.dist_bar_spacing_m = self.sp_dist_sp.value()
        it.double_layer = self.chk_dbl.isChecked()
        return it


class StairSubTab(BaseElementTab):
    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(
            project,
            [
                "รหัส",
                "รายการ",
                "จำนวน",
                "กว้าง×นอน×สูง (ม.)",
                "จำนวนขั้น",
                "ชานพัก (ตร.ม.)",
                "คอนกรีต (ลบ.ม.)",
                "ไม้แบบ (ตร.ม.)",
                "เหล็กสุทธิ (กก.)",
            ],
            "งานบันได คสล. และชานพัก (RC Stair)",
            parent,
        )
        self.refresh()

    def _get_items(self) -> list:
        return self.project.stairs

    def _open_editor(self, item=None):
        dlg = StairDialog(self.project, item, self)
        return dlg.get_item() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def refresh(self) -> None:
        items = self.project.stairs
        self.table.setRowCount(len(items))
        tot_conc, tot_fw, tot_rb = 0.0, 0.0, 0.0
        for row, it in enumerate(items):
            res = calculate_stair(it, self.project.settings)
            tot_conc += res.concrete_m3
            tot_fw += res.formwork_m2
            tot_rb += res.total_rebar_net_kg
            vals = [
                (it.code, False),
                (it.description, False),
                (str(it.count), True),
                (f"{it.stair_width_m:.2f}×{it.flight_run_m:.2f}×{it.flight_rise_m:.2f}", False),
                (str(it.num_risers), True),
                (f"{it.landing_area_m2:,.2f}", True),
                (f"{res.concrete_m3:,.3f}", True),
                (f"{res.formwork_m2:,.2f}", True),
                (f"{res.total_rebar_net_kg:,.1f}", True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                self.table.setItem(row, col, _item_cell(txt, ralign))

        self.summary_label.setText(
            f"รวมบันได {len(items)} รายการ  |  คอนกรีตสุทธิ {tot_conc:,.3f} ลบ.ม.  |  "
            f"ไม้แบบสุทธิ {tot_fw:,.2f} ตร.ม.  |  เหล็กสุทธิ {tot_rb:,.1f} กก."
        )


class SlabStairTab(QWidget):
    """Combined tab hosting Slab and Stair sub-tabs."""

    data_changed = Signal()

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.tabs = QTabWidget()
        self.slab_tab = SlabSubTab(project)
        self.stair_tab = StairSubTab(project)
        self.tabs.addTab(self.slab_tab, "พื้น คสล. / พื้นสำเร็จรูป")
        self.tabs.addTab(self.stair_tab, "บันได คสล.")
        layout.addWidget(self.tabs)

        self.slab_tab.data_changed.connect(self.data_changed.emit)
        self.stair_tab.data_changed.connect(self.data_changed.emit)

    def set_project(self, project: Project) -> None:
        self.slab_tab.set_project(project)
        self.stair_tab.set_project(project)

    def refresh(self) -> None:
        self.slab_tab.refresh()
        self.stair_tab.refresh()


# =============================================================================
# 5. Steel Roof Structure Dialog & Tab
# =============================================================================
ROOF_MEMBER_TYPES = [
    "จันทัน/โครงถัก",
    "แป",
    "อะเส/ขื่อ",
    "ดั้ง/ค้ำยัน",
    "เชิงชาย",
    "วัสดุมุงหลังคา",
]


class SteelRoofDialog(QDialog):
    def __init__(self, project: Project, item: Optional[SteelRoofItem] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ข้อมูลโครงหลังคาเหล็ก / เชิงชาย / วัสดุมุง")
        self.setMinimumWidth(480)
        it = deepcopy(item) if item else SteelRoofItem()
        profiles = list(project.settings.steel_profiles.keys())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_code = QLineEdit(it.code)
        self.cb_type = _combo(ROOF_MEMBER_TYPES, it.member_type)
        self.ed_desc = QLineEdit(it.description)
        self.cb_profile = _combo([""] + profiles, it.profile_name)
        self.sp_count = _ispin(it.count, 1, 9999)
        self.sp_len = _dspin(it.length_m, 0.0, 5000.0, 2, 0.5)
        self.sp_area = _dspin(it.area_m2, 0.0, 50000.0, 2, 1.0)
        self.sp_paint = _ispin(it.paint_coats, 0, 3)

        form.addRow("รหัสชิ้นส่วน:", self.ed_code)
        form.addRow("ประเภทชิ้นส่วน:", self.cb_type)
        form.addRow("คำอธิบาย:", self.ed_desc)
        form.addRow("หน้าตัดเหล็กรูปพรรณ:", self.cb_profile)
        form.addRow("จำนวนชิ้น/แถว:", self.sp_count)
        form.addRow("ความยาวต่อชิ้น (ม.):", self.sp_len)
        form.addRow("พื้นที่หลังคา (ตร.ม. - สำหรับวัสดุมุง):", self.sp_area)
        form.addRow("ทาสีกันสนิม (จำนวนเที่ยว, 0=ไม่ทา):", self.sp_paint)
        layout.addLayout(form)

        self.cb_type.currentTextChanged.connect(self._toggle_fields)
        self._toggle_fields(self.cb_type.currentText())

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._orig = it

    def _toggle_fields(self, member_type: str) -> None:
        is_sheet = member_type == "วัสดุมุงหลังคา"
        is_fascia = member_type == "เชิงชาย"
        self.cb_profile.setEnabled(not is_sheet and not is_fascia)
        self.sp_paint.setEnabled(not is_sheet and not is_fascia)
        self.sp_len.setEnabled(not is_sheet)
        self.sp_area.setEnabled(is_sheet)

    def get_item(self) -> SteelRoofItem:
        it = self._orig
        it.code = self.ed_code.text().strip() or "RF1"
        it.member_type = self.cb_type.currentText()
        it.description = self.ed_desc.text().strip()
        it.profile_name = (
            ""
            if it.member_type in ("วัสดุมุงหลังคา", "เชิงชาย")
            else self.cb_profile.currentText()
        )
        it.count = self.sp_count.value()
        it.length_m = self.sp_len.value()
        it.area_m2 = self.sp_area.value()
        it.paint_coats = self.sp_paint.value()
        return it


class SteelRoofTab(BaseElementTab):
    supports_3d_rebar: bool = False

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(
            project,
            [
                "รหัส",
                "ประเภท",
                "รายการ",
                "หน้าตัดเหล็ก",
                "จำนวน",
                "ยาวรวม (ม.)",
                "น้ำหนักสุทธิ (กก.)",
                "สั่งซื้อ (เส้น 6 ม.)",
                "ทาสี (ตร.ม.)",
                "พื้นที่มุง (ตร.ม.)",
            ],
            "หมวดโครงหลังคาเหล็ก เชิงชาย และวัสดุมุง (Steel Roof Structure)",
            parent,
        )
        self.refresh()

    def _get_items(self) -> list:
        return self.project.steel_roofs

    def _open_editor(self, item=None):
        dlg = SteelRoofDialog(self.project, item, self)
        return dlg.get_item() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def refresh(self) -> None:
        items = self.project.steel_roofs
        self.table.setRowCount(len(items))
        tot_kg, tot_bars, tot_paint, tot_roof = 0.0, 0, 0.0, 0.0
        for row, it in enumerate(items):
            res = calculate_steel_roof(it, self.project.settings)
            tot_kg += res.gross_weight_kg
            tot_bars += res.standard_bars_6m
            tot_paint += res.paint_area_m2
            tot_roof += res.roof_sheet_gross_m2
            vals = [
                (it.code, False),
                (it.member_type, False),
                (it.description, False),
                (it.profile_name or "-", False),
                (str(it.count), True),
                (f"{res.total_length_m:,.2f}" if res.total_length_m > 0 else "-", True),
                (f"{res.net_weight_kg:,.1f}" if res.net_weight_kg > 0 else "-", True),
                (str(res.standard_bars_6m) if res.standard_bars_6m > 0 else "-", True),
                (f"{res.paint_area_m2:,.2f}" if res.paint_area_m2 > 0 else "-", True),
                (f"{res.roof_sheet_net_m2:,.2f}" if res.roof_sheet_net_m2 > 0 else "-", True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                self.table.setItem(row, col, _item_cell(txt, ralign))

        self.summary_label.setText(
            f"เหล็กรูปพรรณรวมเผื่อ {tot_kg:,.1f} กก. (~{tot_bars} เส้น 6 ม.)  |  "
            f"ทาสีกันสนิม {tot_paint:,.2f} ตร.ม.  |  วัสดุมุงรวมเผื่อ {tot_roof:,.2f} ตร.ม."
        )
