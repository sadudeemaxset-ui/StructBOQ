"""Thai structural engineering standards (มอก. / วสท. / กรมบัญชีกลาง).

Provides default lookup tables for:
- Deformed & round reinforcing steel bars (RB6 .. DB32)
- Welded wire mesh (ไวร์เมช)
- Structural steel sections (เหล็กตัวซี, เหล็กกล่อง, H-Beam, เหล็กฉาก, ท่อเหล็ก)
- Material waste percentages & lap/hook parameters
- Default unit prices (Material + Labor in THB)
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict


@dataclass
class RebarSpec:
    """Standard reinforcing bar specification."""

    name: str  # e.g. "DB12"
    grade: str  # e.g. "SD40" or "SR24"
    diameter_mm: float
    weight_per_m: float  # kg/m (theoretical = d^2 / 162.2)
    standard_length_m: float = 10.0  # standard Thai rebar length = 10m
    waste_pct: float = 7.0  # Comptroller General waste %

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RebarSpec":
        return cls(**data)


@dataclass
class SteelProfileSpec:
    """Standard structural steel section specification (6m standard length in Thailand)."""

    name: str
    category: str  # e.g. "เหล็กตัวซี", "เหล็กกล่อง", "H-Beam", "เหล็กฉาก", "ท่อเหล็ก"
    weight_per_m: float  # kg/m
    surface_area_per_m: float  # m2/m for anti-rust painting
    standard_length_m: float = 6.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "SteelProfileSpec":
        return cls(**data)


@dataclass
class UnitPrice:
    """Material and labor unit price (THB)."""

    material_rate: float = 0.0
    labor_rate: float = 0.0
    unit: str = ""
    description: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "UnitPrice":
        return cls(**data)


# Standard Thai Rebar Table (มอก. 20-2559 / มอก. 24-2559 & Waste % กรมบัญชีกลาง)
DEFAULT_REBAR_SPECS: Dict[str, RebarSpec] = {
    "RB6": RebarSpec("RB6", "SR24", 6.0, 0.222, 10.0, 5.0),
    "RB9": RebarSpec("RB9", "SR24", 9.0, 0.499, 10.0, 5.0),
    "DB10": RebarSpec("DB10", "SD40", 10.0, 0.617, 10.0, 7.0),
    "DB12": RebarSpec("DB12", "SD40", 12.0, 0.888, 10.0, 7.0),
    "DB16": RebarSpec("DB16", "SD40", 16.0, 1.578, 10.0, 9.0),
    "DB20": RebarSpec("DB20", "SD40", 20.0, 2.466, 10.0, 11.0),
    "DB25": RebarSpec("DB25", "SD40", 25.0, 3.853, 10.0, 13.0),
    "DB28": RebarSpec("DB28", "SD40", 28.0, 4.834, 10.0, 13.0),
    "DB32": RebarSpec("DB32", "SD40", 32.0, 6.313, 10.0, 13.0),
}

# Wiremesh weights (kg/m2)
DEFAULT_WIREMESH_SPECS: Dict[str, float] = {
    "WM4-200": 0.99,
    "WM4-150": 1.32,
    "WM6-200": 2.22,
    "WM6-150": 2.96,
}

# Standard Thai Structural Steel Sections
DEFAULT_STEEL_PROFILES: Dict[str, SteelProfileSpec] = {
    # Light Lip Channel (เหล็กตัวซี)
    "C 75x45x15x2.3": SteelProfileSpec("C 75x45x15x2.3", "เหล็กตัวซี", 3.25, 0.37, 6.0),
    "C 100x50x20x2.3": SteelProfileSpec("C 100x50x20x2.3", "เหล็กตัวซี", 4.06, 0.46, 6.0),
    "C 100x50x20x3.2": SteelProfileSpec("C 100x50x20x3.2", "เหล็กตัวซี", 5.50, 0.46, 6.0),
    "C 125x50x20x2.3": SteelProfileSpec("C 125x50x20x2.3", "เหล็กตัวซี", 4.51, 0.51, 6.0),
    "C 125x50x20x3.2": SteelProfileSpec("C 125x50x20x3.2", "เหล็กตัวซี", 6.13, 0.51, 6.0),
    "C 150x50x20x3.2": SteelProfileSpec("C 150x50x20x3.2", "เหล็กตัวซี", 6.76, 0.56, 6.0),
    "2C 100x50x20x2.3": SteelProfileSpec("2C 100x50x20x2.3", "เหล็กตัวซีคู่", 8.12, 0.60, 6.0),
    "2C 125x50x20x3.2": SteelProfileSpec("2C 125x50x20x3.2", "เหล็กตัวซีคู่", 12.26, 0.70, 6.0),
    # Rectangular Box Tube (เหล็กกล่องแบน)
    "BOX 50x25x2.0": SteelProfileSpec("BOX 50x25x2.0", "เหล็กกล่องแบน", 2.23, 0.15, 6.0),
    "BOX 75x38x2.3": SteelProfileSpec("BOX 75x38x2.3", "เหล็กกล่องแบน", 3.85, 0.23, 6.0),
    "BOX 100x50x2.3": SteelProfileSpec("BOX 100x50x2.3", "เหล็กกล่องแบน", 5.19, 0.30, 6.0),
    "BOX 100x50x3.2": SteelProfileSpec("BOX 100x50x3.2", "เหล็กกล่องแบน", 7.11, 0.30, 6.0),
    "BOX 150x50x3.2": SteelProfileSpec("BOX 150x50x3.2", "เหล็กกล่องแบน", 9.62, 0.40, 6.0),
    # Square Tube (เหล็กกล่องจัตุรัส)
    "SQ 50x50x2.3": SteelProfileSpec("SQ 50x50x2.3", "เหล็กกล่องจัตุรัส", 3.38, 0.20, 6.0),
    "SQ 75x75x2.3": SteelProfileSpec("SQ 75x75x2.3", "เหล็กกล่องจัตุรัส", 5.19, 0.30, 6.0),
    "SQ 100x100x3.2": SteelProfileSpec("SQ 100x100x3.2", "เหล็กกล่องจัตุรัส", 9.62, 0.40, 6.0),
    # H-Beam / Wide Flange
    "H 100x100x6x8": SteelProfileSpec("H 100x100x6x8", "H-Beam", 17.20, 0.58, 6.0),
    "H 150x150x7x10": SteelProfileSpec("H 150x150x7x10", "H-Beam", 31.50, 0.88, 6.0),
    "H 200x100x5.5x8": SteelProfileSpec("H 200x100x5.5x8", "H-Beam", 21.30, 0.78, 6.0),
    "H 200x200x8x12": SteelProfileSpec("H 200x200x8x12", "H-Beam", 49.90, 1.18, 6.0),
    # Equal Angle (เหล็กฉาก)
    "L 50x50x4": SteelProfileSpec("L 50x50x4", "เหล็กฉาก", 3.06, 0.20, 6.0),
    "L 65x65x6": SteelProfileSpec("L 65x65x6", "เหล็กฉาก", 5.91, 0.26, 6.0),
    "L 75x75x6": SteelProfileSpec("L 75x75x6", "เหล็กฉาก", 6.85, 0.30, 6.0),
    # Round Steel Pipe (ท่อเหล็กกลม)
    "PIPE 2\" (60.5x2.3)": SteelProfileSpec("PIPE 2\" (60.5x2.3)", "ท่อเหล็กกลม", 3.30, 0.19, 6.0),
    "PIPE 3\" (89.1x3.2)": SteelProfileSpec("PIPE 3\" (89.1x3.2)", "ท่อเหล็กกลม", 6.78, 0.28, 6.0),
}

# Default waste & allowance percentages
DEFAULT_WASTE_PCT: Dict[str, float] = {
    "concrete": 5.0,
    "lean_concrete": 5.0,
    "sand": 10.0,
    "formwork": 5.0,
    "precast_plank": 3.0,
    "wiremesh": 10.0,
    "structural_steel": 5.0,
    "roof_sheet": 8.0,
}

# Default Unit Prices (THB) - Editable in BOQ or Settings
DEFAULT_UNIT_PRICES: Dict[str, UnitPrice] = {
    "excavation": UnitPrice(0.0, 140.0, "ลบ.ม.", "งานขุดดินฐานราก"),
    "backfill": UnitPrice(0.0, 110.0, "ลบ.ม.", "งานดินถมกลับและบดอัดแน่น"),
    "sand_bed": UnitPrice(480.0, 120.0, "ลบ.ม.", "ทรายหยาบรองพื้นบดอัดแน่น"),
    "lean_concrete": UnitPrice(1850.0, 350.0, "ลบ.ม.", "คอนกรีตหยาบ 1:3:5 รองก้นฐานราก"),
    "pile_i18": UnitPrice(260.0, 160.0, "เมตร", "เสาเข็ม คอร. รูปตัวไอ 0.18x0.18 ม. พร้อมตอก"),
    "pile_i22": UnitPrice(340.0, 180.0, "เมตร", "เสาเข็ม คอร. รูปตัวไอ 0.22x0.22 ม. พร้อมตอก"),
    "pile_i26": UnitPrice(430.0, 210.0, "เมตร", "เสาเข็ม คอร. รูปตัวไอ 0.26x0.26 ม. พร้อมตอก"),
    "pile_bored35": UnitPrice(1150.0, 450.0, "เมตร", "เสาเข็มเจาะระบบแห้ง Ø0.35 ม."),
    "pile_cut": UnitPrice(0.0, 250.0, "ต้น", "งานตัดหัวเสาเข็ม"),
    "concrete_struct": UnitPrice(2350.0, 420.0, "ลบ.ม.", "คอนกรีตผสมเสร็จ 240 ksc (Cube)"),
    "formwork_footing": UnitPrice(320.0, 180.0, "ตร.ม.", "ไม้แบบฐานรากพร้อมค้ำยัน"),
    "formwork_column": UnitPrice(380.0, 220.0, "ตร.ม.", "ไม้แบบเสาพร้อมค้ำยัน"),
    "formwork_beam": UnitPrice(400.0, 240.0, "ตร.ม.", "ไม้แบบคานและท้องคานพร้อมค้ำยัน"),
    "formwork_slab": UnitPrice(360.0, 210.0, "ตร.ม.", "ไม้แบบท้องพื้นและข้างพื้นพร้อมค้ำยัน"),
    "formwork_stair": UnitPrice(420.0, 280.0, "ตร.ม.", "ไม้แบบบันได คสล. พร้อมค้ำยัน"),
    "rebar_sr24": UnitPrice(27.0, 5.5, "กก.", "เหล็กเส้นกลม SR24 (RB6-RB9)"),
    "rebar_sd40": UnitPrice(26.5, 5.0, "กก.", "เหล็กข้ออ้อย SD40 (DB10-DB32)"),
    "tie_wire": UnitPrice(45.0, 0.0, "กก.", "ลวดผูกเหล็กเบอร์ 18"),
    "precast_plank": UnitPrice(340.0, 95.0, "ตร.ม.", "แผ่นพื้นสำเร็จรูปท้องเรียบหนา 5 ซม."),
    "wiremesh": UnitPrice(48.0, 15.0, "ตร.ม.", "ตะแกรงเหล็กไวร์เมชกันร้าว"),
    "structural_steel": UnitPrice(34.0, 14.0, "กก.", "เหล็กรูปพรรณโครงหลังคา (รวมตัด-เชื่อม-ติดตั้ง)"),
    "steel_paint": UnitPrice(65.0, 45.0, "ตร.ม.", "ทาสีกันสนิมเหล็กโครงหลังคา (2 เที่ยว)"),
    "roof_sheet": UnitPrice(290.0, 120.0, "ตร.ม.", "วัสดุมุงหลังคาพร้อมอุปกรณ์ยึด"),
    "fascia_board": UnitPrice(185.0, 95.0, "เมตร", "ไม้เชิงชายไฟเบอร์ซีเมนต์"),
}

PILE_PRICE_KEYS: Dict[str, str] = {
    "เสาเข็มไอ I-18": "pile_i18",
    "เสาเข็มไอ I-22": "pile_i22",
    "เสาเข็มไอ I-26": "pile_i26",
    "เสาเข็มเจาะ Ø0.35 ม.": "pile_bored35",
}


def copy_default_rebar_specs() -> Dict[str, RebarSpec]:
    return {k: RebarSpec.from_dict(v.to_dict()) for k, v in DEFAULT_REBAR_SPECS.items()}


def copy_default_steel_profiles() -> Dict[str, SteelProfileSpec]:
    return {k: SteelProfileSpec.from_dict(v.to_dict()) for k, v in DEFAULT_STEEL_PROFILES.items()}


def copy_default_unit_prices() -> Dict[str, UnitPrice]:
    return {k: UnitPrice.from_dict(v.to_dict()) for k, v in DEFAULT_UNIT_PRICES.items()}
