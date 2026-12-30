"""CAD (.DXF / .DWG) Layer Inspector and Import Dialog."""

from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..core.models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    Project,
    SlabItem,
    SteelRoofItem,
)
from ..importers.cad_importer import (
    CADImportResult,
    UNIT_SCALES,
    create_sample_dxf,
    import_cad_file,
)


class CADImportDialog(QDialog):
    """Dialog to inspect CAD layers (lengths, areas, block counts) and import into project."""

    def __init__(self, project: Project, parent=None) -> None:
        super().__init__(parent)
        self.project = project
        self.setWindowTitle("นำเข้าไฟล์ CAD (.DXF / .DWG) — ดึงความยาว พื้นที่ และจำนวนตามเลเยอร์")
        self.resize(860, 560)
        self._filepath: Optional[Path] = None
        self._result: Optional[CADImportResult] = None
        self.imported_count: int = 0

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # File & Unit row
        top = QHBoxLayout()
        self.btn_browse = QPushButton("เลือกไฟล์ .DXF / .DWG")
        self.btn_browse.setProperty("variant", "accent")
        self.btn_sample = QPushButton("สร้างและลองไฟล์ DXF ตัวอย่าง")
        self.btn_sample.setProperty("variant", "secondary")
        self.lbl_path = QLabel("ยังไม่ได้เลือกไฟล์ CAD")
        self.lbl_path.setStyleSheet("color: #475569; font-weight: bold;")

        top.addWidget(self.btn_browse)
        top.addWidget(self.btn_sample)
        top.addWidget(self.lbl_path, stretch=1)
        top.addWidget(QLabel("หน่วยในแบบ CAD:"))
        self.cb_unit = QComboBox()
        self.cb_unit.addItem("ตรวจจับอัตโนมัติ", None)
        for label, scale in UNIT_SCALES.items():
            self.cb_unit.addItem(label, scale)
        top.addWidget(self.cb_unit)
        layout.addLayout(top)

        self.lbl_warn = QLabel("")
        self.lbl_warn.setStyleSheet("color: #b45309;")
        layout.addWidget(self.lbl_warn)

        # Layer table
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "ชื่อเลเยอร์ (Layer)",
            "จำนวน Object",
            "เส้น/Polyline",
            "รูปปิด (Closed)",
            "ความยาวรวม (ม.)",
            "พื้นที่รวม (ตร.ม.)",
            "จำนวน Block (Insert)",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, stretch=1)

        # Target assignment bar
        bot = QHBoxLayout()
        bot.addWidget(QLabel("ส่งเลเยอร์ที่เลือกเข้าหมวด:"))
        self.cb_target = QComboBox()
        self.cb_target.addItems([
            "คาน คสล. (ใช้ความยาวรวม ม.)",
            "พื้น คสล. หล่อในที่ (ใช้พื้นที่รวม ตร.ม.)",
            "พื้นแผ่นสำเร็จรูป (ใช้พื้นที่รวม ตร.ม.)",
            "เสา คสล. (ใช้จำนวน Block หรือ รูปปิด)",
            "ฐานราก (ใช้จำนวน Block หรือ รูปปิด)",
            "โครงหลังคาเหล็ก (ใช้ความยาวรวม ม.)",
            "วัสดุมุงหลังคา (ใช้พื้นที่รวม ตร.ม.)",
        ])
        self.btn_import = QPushButton("นำเข้าเลเยอร์ที่เลือกเข้าโปรเจค")
        self.btn_import.setProperty("variant", "accent")
        self.btn_close = QPushButton("ปิดหน้าต่าง")
        self.btn_close.setProperty("variant", "secondary")

        bot.addWidget(self.cb_target, stretch=1)
        bot.addWidget(self.btn_import)
        bot.addWidget(self.btn_close)
        layout.addLayout(bot)

        self.btn_browse.clicked.connect(self._browse)
        self.btn_sample.clicked.connect(self._load_sample_dxf)
        self.cb_unit.currentIndexChanged.connect(self._reload)
        self.btn_import.clicked.connect(self._import_selected_layer)
        self.btn_close.clicked.connect(self.accept)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "เลือกไฟล์ CAD", "", "CAD Files (*.dxf *.dwg)"
        )
        if path:
            self._filepath = Path(path)
            self._reload()

    def _load_sample_dxf(self) -> None:
        tmp = Path(tempfile.gettempdir()) / "structboq_sample_plan.dxf"
        create_sample_dxf(tmp)
        self._filepath = tmp
        self._reload()

    def _reload(self) -> None:
        if not self._filepath:
            return
        scale_override = self.cb_unit.currentData()
        try:
            res = import_cad_file(self._filepath, unit_scale_override=scale_override)
        except Exception as exc:
            QMessageBox.warning(self, "นำเข้าไฟล์ CAD ไม่สำเร็จ", str(exc))
            return

        self._result = res
        self.lbl_path.setText(f"{self._filepath.name}  [หน่วย: {res.detected_unit_label}]")
        self.lbl_warn.setText(" | ".join(res.warnings) if res.warnings else "")

        layers = list(res.layers.values())
        self.table.setRowCount(len(layers))
        for row, lay in enumerate(layers):
            vals = [
                (lay.layer, False),
                (str(lay.entity_count), True),
                (str(lay.line_count + lay.polyline_count), True),
                (str(lay.closed_polyline_count + lay.circle_count), True),
                (f"{lay.total_length_m:,.2f}", True),
                (f"{lay.total_area_m2:,.2f}", True),
                (str(lay.insert_count), True),
            ]
            for col, (txt, ralign) in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if ralign:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, col, it)

    def _import_selected_layer(self) -> None:
        if not self._result:
            QMessageBox.information(self, "แจ้งเตือน", "กรุณาเลือกไฟล์ CAD ก่อน")
            return
        row = self.table.currentRow()
        layers = list(self._result.layers.values())
        if row < 0 or row >= len(layers):
            QMessageBox.information(self, "แจ้งเตือน", "กรุณาเลือกเลเยอร์จากตาราง")
            return

        lay = layers[row]
        target = self.cb_target.currentText()
        est_count = lay.insert_count or lay.closed_polyline_count or lay.circle_count or lay.entity_count

        if target.startswith("คาน"):
            if lay.total_length_m <= 0:
                QMessageBox.warning(self, "ไม่มีความยาว", "เลเยอร์นี้ไม่มีเส้นที่มีความยาว")
                return
            self.project.beams.append(
                BeamItem(
                    code=f"CAD-{lay.layer}",
                    description=f"คานจากเลเยอร์ CAD: {lay.layer}",
                    count=1,
                    length_m=round(lay.total_length_m, 2),
                )
            )
        elif target.startswith("พื้น คสล."):
            if lay.total_area_m2 <= 0:
                QMessageBox.warning(self, "ไม่มีพื้นที่ปิด", "เลเยอร์นี้ไม่มีรูปหลายเหลี่ยมปิด (Closed Polyline)")
                return
            self.project.slabs.append(
                SlabItem(
                    code=f"CAD-{lay.layer}",
                    description=f"พื้นหล่อในที่จากเลเยอร์ CAD: {lay.layer}",
                    slab_type="cast_in_place",
                    area_override_m2=round(lay.total_area_m2, 2),
                )
            )
        elif target.startswith("พื้นแผ่นสำเร็จรูป"):
            if lay.total_area_m2 <= 0:
                QMessageBox.warning(self, "ไม่มีพื้นที่ปิด", "เลเยอร์นี้ไม่มีรูปหลายเหลี่ยมปิด")
                return
            self.project.slabs.append(
                SlabItem(
                    code=f"CAD-{lay.layer}",
                    description=f"พื้นสำเร็จรูปจากเลเยอร์ CAD: {lay.layer}",
                    slab_type="precast_plank",
                    area_override_m2=round(lay.total_area_m2, 2),
                )
            )
        elif target.startswith("เสา"):
            self.project.columns.append(
                ColumnItem(
                    code=f"CAD-{lay.layer}",
                    description=f"เสาจากเลเยอร์ CAD: {lay.layer}",
                    count=max(1, est_count),
                )
            )
        elif target.startswith("ฐานราก"):
            self.project.footings.append(
                FootingItem(
                    code=f"CAD-{lay.layer}",
                    description=f"ฐานรากจากเลเยอร์ CAD: {lay.layer}",
                    count=max(1, est_count),
                )
            )
        elif target.startswith("โครงหลังคาเหล็ก"):
            if lay.total_length_m <= 0:
                QMessageBox.warning(self, "ไม่มีความยาว", "เลเยอร์นี้ไม่มีเส้นที่มีความยาว")
                return
            self.project.steel_roofs.append(
                SteelRoofItem(
                    code=f"CAD-{lay.layer}",
                    member_type="จันทัน/โครงถัก",
                    description=f"โครงเหล็กจากเลเยอร์ CAD: {lay.layer}",
                    count=1,
                    length_m=round(lay.total_length_m, 2),
                )
            )
        elif target.startswith("วัสดุมุงหลังคา"):
            if lay.total_area_m2 <= 0:
                QMessageBox.warning(self, "ไม่มีพื้นที่ปิด", "เลเยอร์นี้ไม่มีรูปหลายเหลี่ยมปิด")
                return
            self.project.steel_roofs.append(
                SteelRoofItem(
                    code=f"CAD-{lay.layer}",
                    member_type="วัสดุมุงหลังคา",
                    description=f"วัสดุมุงหลังคาจากเลเยอร์ CAD: {lay.layer}",
                    profile_name="",
                    count=1,
                    length_m=0.0,
                    area_m2=round(lay.total_area_m2, 2),
                    paint_coats=0,
                )
            )

        self.imported_count += 1
        QMessageBox.information(
            self,
            "นำเข้าสำเร็จ",
            f"นำเข้าเลเยอร์ '{lay.layer}' เข้าหมวด {target} เรียบร้อยแล้ว",
        )
