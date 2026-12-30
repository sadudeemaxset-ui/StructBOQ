"""Settings & Standards Dialog for customizing rebar, steel profiles, waste %, and unit prices."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.models import ProjectSettings
from ..core.standards import (
    DEFAULT_WASTE_PCT,
    RebarSpec,
    SteelProfileSpec,
    UnitPrice,
    copy_default_rebar_specs,
    copy_default_steel_profiles,
    copy_default_unit_prices,
)


class SettingsDialog(QDialog):
    """Multi-tab configuration dialog for engineering standards, waste %, and pricing."""

    def __init__(self, settings: ProjectSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ตั้งค่ามาตรฐานเหล็ก ส่วนเผื่อ (%) และราคากลางเริ่มต้น")
        self.resize(820, 560)
        self.settings = settings

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        self._build_rebar_tab()
        self._build_steel_tab()
        self._build_rules_tab()
        self._build_prices_tab()

        layout.addWidget(self.tabs, stretch=1)

        bottom = QHBoxLayout()
        self.btn_reset_defaults = QPushButton("คืนค่ามาตรฐานเริ่มต้น (มอก./กรมบัญชีกลาง)")
        self.btn_reset_defaults.setProperty("variant", "secondary")
        bottom.addWidget(self.btn_reset_defaults)
        bottom.addStretch()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        bottom.addWidget(buttons)
        layout.addLayout(bottom)

        self.btn_reset_defaults.clicked.connect(self._reset_defaults)

    # --- Tab 1: Rebar Table ---
    def _build_rebar_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("แก้ไขน้ำหนัก (กก./ม.), ความยาวมาตรฐาน และ % เผื่อของเหล็กแต่ละขนาดได้โดยตรง:"))
        bar.addStretch()
        btn_add = QPushButton("+ เพิ่มขนาดเหล็ก")
        btn_add.setProperty("variant", "accent")
        btn_add.clicked.connect(self._add_rebar_row)
        bar.addWidget(btn_add)
        lay.addLayout(bar)

        self.rb_table = QTableWidget(0, 6)
        self.rb_table.setHorizontalHeaderLabels([
            "ชื่อขนาด (เช่น DB16)",
            "ชั้นคุณภาพ",
            "เส้นผ่านศูนย์กลาง (มม.)",
            "น้ำหนัก (กก./ม.)",
            "ยาวมาตรฐาน (ม.)",
            "เผื่อ (%)",
        ])
        self.rb_table.horizontalHeader().setStretchLastSection(True)
        self.rb_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.rb_table.verticalHeader().setVisible(False)
        lay.addWidget(self.rb_table)
        self._populate_rebar()
        self.tabs.addTab(tab, "ตารางเหล็กเสริม (Rebar)")

    def _populate_rebar(self) -> None:
        specs = list(self.settings.rebar_specs.values())
        self.rb_table.setRowCount(len(specs))
        for r, sp in enumerate(specs):
            vals = [
                sp.name,
                sp.grade,
                f"{sp.diameter_mm:g}",
                f"{sp.weight_per_m:.3f}",
                f"{sp.standard_length_m:g}",
                f"{sp.waste_pct:g}",
            ]
            for c, txt in enumerate(vals):
                self.rb_table.setItem(r, c, QTableWidgetItem(txt))

    def _add_rebar_row(self) -> None:
        r = self.rb_table.rowCount()
        self.rb_table.insertRow(r)
        for c, txt in enumerate(["DB14", "SD40", "14", "1.208", "10", "9"]):
            self.rb_table.setItem(r, c, QTableWidgetItem(txt))

    # --- Tab 2: Structural Steel Table ---
    def _build_steel_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("ตารางหน้าตัดเหล็กรูปพรรณสำหรับโครงหลังคา (น้ำหนัก กก./ม. และพื้นที่ผิวทาสี ตร.ม./ม.):"))
        bar.addStretch()
        btn_add = QPushButton("+ เพิ่มหน้าตัดเหล็ก")
        btn_add.setProperty("variant", "accent")
        btn_add.clicked.connect(self._add_steel_row)
        bar.addWidget(btn_add)
        lay.addLayout(bar)

        self.st_table = QTableWidget(0, 5)
        self.st_table.setHorizontalHeaderLabels([
            "ชื่อหน้าตัด",
            "ประเภท",
            "น้ำหนัก (กก./ม.)",
            "พื้นที่ทาสี (ตร.ม./ม.)",
            "ยาวมาตรฐาน (ม.)",
        ])
        self.st_table.horizontalHeader().setStretchLastSection(True)
        self.st_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.st_table.verticalHeader().setVisible(False)
        lay.addWidget(self.st_table)
        self._populate_steel()
        self.tabs.addTab(tab, "ตารางเหล็กรูปพรรณ")

    def _populate_steel(self) -> None:
        specs = list(self.settings.steel_profiles.values())
        self.st_table.setRowCount(len(specs))
        for r, sp in enumerate(specs):
            vals = [
                sp.name,
                sp.category,
                f"{sp.weight_per_m:.2f}",
                f"{sp.surface_area_per_m:.2f}",
                f"{sp.standard_length_m:g}",
            ]
            for c, txt in enumerate(vals):
                self.st_table.setItem(r, c, QTableWidgetItem(txt))

    def _add_steel_row(self) -> None:
        r = self.st_table.rowCount()
        self.st_table.insertRow(r)
        for c, txt in enumerate(["C 150x65x20x3.2", "เหล็กตัวซี", "7.51", "0.62", "6"]):
            self.st_table.setItem(r, c, QTableWidgetItem(txt))

    # --- Tab 3: Waste & Detailing Rules ---
    def _build_rules_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        form.setContentsMargins(16, 16, 16, 16)

        def _pct(val: float) -> QDoubleSpinBox:
            sb = QDoubleSpinBox()
            sb.setRange(0.0, 50.0)
            sb.setDecimals(1)
            sb.setSuffix(" %")
            sb.setValue(val)
            return sb

        w = self.settings.waste_pct
        self.sp_w_conc = _pct(w.get("concrete", 5.0))
        self.sp_w_lean = _pct(w.get("lean_concrete", 5.0))
        self.sp_w_sand = _pct(w.get("sand", 10.0))
        self.sp_w_fw = _pct(w.get("formwork", 5.0))
        self.sp_w_plank = _pct(w.get("precast_plank", 3.0))
        self.sp_w_wm = _pct(w.get("wiremesh", 10.0))
        self.sp_w_steel = _pct(w.get("structural_steel", 5.0))
        self.sp_w_roof = _pct(w.get("roof_sheet", 8.0))

        self.sp_lap_d = QDoubleSpinBox()
        self.sp_lap_d.setRange(0.0, 80.0)
        self.sp_lap_d.setSuffix(" d")
        self.sp_lap_d.setValue(self.settings.lap_splice_d)

        self.sp_hook_d = QDoubleSpinBox()
        self.sp_hook_d.setRange(0.0, 30.0)
        self.sp_hook_d.setSuffix(" d")
        self.sp_hook_d.setValue(self.settings.hook_d)

        self.sp_st_hook = QDoubleSpinBox()
        self.sp_st_hook.setRange(0.0, 0.50)
        self.sp_st_hook.setDecimals(2)
        self.sp_st_hook.setSuffix(" ม.")
        self.sp_st_hook.setValue(self.settings.stirrup_hook_m)

        self.sp_tiewire = QDoubleSpinBox()
        self.sp_tiewire.setRange(0.0, 100.0)
        self.sp_tiewire.setSuffix(" กก./ตันเหล็ก")
        self.sp_tiewire.setValue(self.settings.tie_wire_kg_per_ton)

        form.addRow("ส่วนเผื่อคอนกรีตโครงสร้าง:", self.sp_w_conc)
        form.addRow("ส่วนเผื่อคอนกรีตหยาบ (Lean):", self.sp_w_lean)
        form.addRow("ส่วนเผื่อทรายรองพื้น:", self.sp_w_sand)
        form.addRow("ส่วนเผื่อไม้แบบ:", self.sp_w_fw)
        form.addRow("ส่วนเผื่อแผ่นพื้นสำเร็จรูป:", self.sp_w_plank)
        form.addRow("ส่วนเผื่อซ้อนทาบไวร์เมช:", self.sp_w_wm)
        form.addRow("ส่วนเผื่อเหล็กรูปพรรณ:", self.sp_w_steel)
        form.addRow("ส่วนเผื่อวัสดุมุงหลังคา:", self.sp_w_roof)
        form.addRow("ระยะทาบต่อเหล็กเสริม (Lap Splice):", self.sp_lap_d)
        form.addRow("ระยะงอขอมาตรฐานปลายเหล็ก (Hook):", self.sp_hook_d)
        form.addRow("ระยะงอขอเหล็กปลอกรวม 2 ปลาย:", self.sp_st_hook)
        form.addRow("อัตราสิ้นเปลืองลวดผูกเหล็ก:", self.sp_tiewire)

        self.tabs.addTab(tab, "กฎการคำนวณและส่วนเผื่อ (%)")

    # --- Tab 4: Default Unit Prices ---
    def _build_prices_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.addWidget(QLabel("กำหนดราคากลางเริ่มต้น (บาท/หน่วย) สำหรับสร้างตาราง BOQ:"))
        self.pr_table = QTableWidget(0, 5)
        self.pr_table.setHorizontalHeaderLabels([
            "รหัสราคา",
            "รายการ",
            "หน่วย",
            "ค่าวัสดุ/หน่วย (บาท)",
            "ค่าแรง/หน่วย (บาท)",
        ])
        self.pr_table.horizontalHeader().setStretchLastSection(True)
        self.pr_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.pr_table.verticalHeader().setVisible(False)
        lay.addWidget(self.pr_table)
        self._populate_prices()
        self.tabs.addTab(tab, "ราคากลางต่อหน่วย")

    def _populate_prices(self) -> None:
        items = list(self.settings.unit_prices.items())
        self.pr_table.setRowCount(len(items))
        for r, (key, up) in enumerate(items):
            it_key = QTableWidgetItem(key)
            it_key.setFlags(it_key.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.pr_table.setItem(r, 0, it_key)
            self.pr_table.setItem(r, 1, QTableWidgetItem(up.description))
            self.pr_table.setItem(r, 2, QTableWidgetItem(up.unit))
            self.pr_table.setItem(r, 3, QTableWidgetItem(f"{up.material_rate:.2f}"))
            self.pr_table.setItem(r, 4, QTableWidgetItem(f"{up.labor_rate:.2f}"))

    def _reset_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "คืนค่าเริ่มต้น",
            "คืนค่าตารางเหล็ก ส่วนเผื่อ และราคากลางทั้งหมดเป็นค่ามาตรฐานเริ่มต้นใช่หรือไม่?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.settings.rebar_specs = copy_default_rebar_specs()
        self.settings.steel_profiles = copy_default_steel_profiles()
        self.settings.waste_pct = dict(DEFAULT_WASTE_PCT)
        self.settings.unit_prices = copy_default_unit_prices()
        self.settings.lap_splice_d = 40.0
        self.settings.hook_d = 12.0
        self.settings.stirrup_hook_m = 0.15
        self.settings.tie_wire_kg_per_ton = 30.0
        self._populate_rebar()
        self._populate_steel()
        self._populate_prices()
        self.sp_w_conc.setValue(5.0)
        self.sp_w_lean.setValue(5.0)
        self.sp_w_sand.setValue(10.0)
        self.sp_w_fw.setValue(5.0)
        self.sp_w_plank.setValue(3.0)
        self.sp_w_wm.setValue(10.0)
        self.sp_w_steel.setValue(5.0)
        self.sp_w_roof.setValue(8.0)
        self.sp_lap_d.setValue(40.0)
        self.sp_hook_d.setValue(12.0)
        self.sp_st_hook.setValue(0.15)
        self.sp_tiewire.setValue(30.0)

    def _on_save(self) -> None:
        try:
            new_rebar = {}
            for r in range(self.rb_table.rowCount()):
                name = self.rb_table.item(r, 0).text().strip()
                if not name:
                    continue
                new_rebar[name] = RebarSpec(
                    name=name,
                    grade=self.rb_table.item(r, 1).text().strip() or "SD40",
                    diameter_mm=float(self.rb_table.item(r, 2).text().strip()),
                    weight_per_m=float(self.rb_table.item(r, 3).text().strip()),
                    standard_length_m=float(self.rb_table.item(r, 4).text().strip()),
                    waste_pct=float(self.rb_table.item(r, 5).text().strip()),
                )

            new_steel = {}
            for r in range(self.st_table.rowCount()):
                name = self.st_table.item(r, 0).text().strip()
                if not name:
                    continue
                new_steel[name] = SteelProfileSpec(
                    name=name,
                    category=self.st_table.item(r, 1).text().strip() or "เหล็กรูปพรรณ",
                    weight_per_m=float(self.st_table.item(r, 2).text().strip()),
                    surface_area_per_m=float(self.st_table.item(r, 3).text().strip()),
                    standard_length_m=float(self.st_table.item(r, 4).text().strip()),
                )

            new_prices = {}
            for r in range(self.pr_table.rowCount()):
                key = self.pr_table.item(r, 0).text().strip()
                if not key:
                    continue
                new_prices[key] = UnitPrice(
                    description=self.pr_table.item(r, 1).text().strip(),
                    unit=self.pr_table.item(r, 2).text().strip(),
                    material_rate=float(self.pr_table.item(r, 3).text().strip()),
                    labor_rate=float(self.pr_table.item(r, 4).text().strip()),
                )
        except Exception as exc:
            QMessageBox.warning(self, "ข้อมูลตัวเลขไม่ถูกต้อง", f"กรุณาตรวจสอบตัวเลขในตาราง: {exc}")
            return

        if new_rebar:
            self.settings.rebar_specs = new_rebar
        if new_steel:
            self.settings.steel_profiles = new_steel
        if new_prices:
            self.settings.unit_prices = new_prices

        self.settings.waste_pct.update({
            "concrete": self.sp_w_conc.value(),
            "lean_concrete": self.sp_w_lean.value(),
            "sand": self.sp_w_sand.value(),
            "formwork": self.sp_w_fw.value(),
            "precast_plank": self.sp_w_plank.value(),
            "wiremesh": self.sp_w_wm.value(),
            "structural_steel": self.sp_w_steel.value(),
            "roof_sheet": self.sp_w_roof.value(),
        })
        self.settings.lap_splice_d = self.sp_lap_d.value()
        self.settings.hook_d = self.sp_hook_d.value()
        self.settings.stirrup_hook_m = self.sp_st_hook.value()
        self.settings.tie_wire_kg_per_ton = self.sp_tiewire.value()
        self.accept()
