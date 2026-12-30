"""Domain data models for StructBOQ projects and structural elements."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from typing import Dict, List, Optional, Tuple
import uuid

from .standards import (
    DEFAULT_WASTE_PCT,
    DEFAULT_WIREMESH_SPECS,
    RebarSpec,
    SteelProfileSpec,
    UnitPrice,
    copy_default_rebar_specs,
    copy_default_steel_profiles,
    copy_default_unit_prices,
)


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


@dataclass
class ProjectInfo:
    """Metadata for a construction project."""

    name: str = "โครงการใหม่ (Untitled Project)"
    owner: str = ""
    location: str = ""
    estimator: str = ""
    date_str: str = field(default_factory=lambda: date.today().isoformat())
    concrete_grade: str = "240 ksc (Cube)"
    currency: str = "บาท"
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ProjectInfo":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class ProjectSettings:
    """Editable engineering tables, waste factors, splice/hook rules, and unit prices."""

    rebar_specs: Dict[str, RebarSpec] = field(default_factory=copy_default_rebar_specs)
    steel_profiles: Dict[str, SteelProfileSpec] = field(default_factory=copy_default_steel_profiles)
    wiremesh_specs: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WIREMESH_SPECS))
    waste_pct: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WASTE_PCT))
    unit_prices: Dict[str, UnitPrice] = field(default_factory=copy_default_unit_prices)

    # Rebar detailing rules
    lap_splice_d: float = 40.0  # 40d lap splice length
    hook_d: float = 12.0  # 12d standard 90-degree hook per end
    stirrup_hook_m: float = 0.15  # total extra length for two 135-degree stirrup hooks
    tie_wire_kg_per_ton: float = 30.0  # 30 kg per 1,000 kg rebar (3%)

    # Pricing summary factors
    overhead_profit_pct: float = 10.0  # ค่าดำเนินการและกำไร (%)
    vat_pct: float = 7.0  # ภาษีมูลค่าเพิ่ม VAT (%)
    apply_vat: bool = True

    def get_rebar(self, name: str) -> Optional[RebarSpec]:
        return self.rebar_specs.get(name)

    def get_steel(self, name: str) -> Optional[SteelProfileSpec]:
        return self.steel_profiles.get(name)

    def get_unit_price(self, key: str) -> UnitPrice:
        return self.unit_prices.get(key, UnitPrice())

    def to_dict(self) -> dict:
        return {
            "rebar_specs": {k: v.to_dict() for k, v in self.rebar_specs.items()},
            "steel_profiles": {k: v.to_dict() for k, v in self.steel_profiles.items()},
            "wiremesh_specs": dict(self.wiremesh_specs),
            "waste_pct": dict(self.waste_pct),
            "unit_prices": {k: v.to_dict() for k, v in self.unit_prices.items()},
            "lap_splice_d": self.lap_splice_d,
            "hook_d": self.hook_d,
            "stirrup_hook_m": self.stirrup_hook_m,
            "tie_wire_kg_per_ton": self.tie_wire_kg_per_ton,
            "overhead_profit_pct": self.overhead_profit_pct,
            "vat_pct": self.vat_pct,
            "apply_vat": self.apply_vat,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ProjectSettings":
        settings = cls()
        if "rebar_specs" in data:
            settings.rebar_specs = {
                k: RebarSpec.from_dict(v) for k, v in data["rebar_specs"].items()
            }
        if "steel_profiles" in data:
            settings.steel_profiles = {
                k: SteelProfileSpec.from_dict(v) for k, v in data["steel_profiles"].items()
            }
        if "wiremesh_specs" in data:
            settings.wiremesh_specs = {k: float(v) for k, v in data["wiremesh_specs"].items()}
        if "waste_pct" in data:
            settings.waste_pct.update({k: float(v) for k, v in data["waste_pct"].items()})
        if "unit_prices" in data:
            for k, v in data["unit_prices"].items():
                settings.unit_prices[k] = UnitPrice.from_dict(v)
        for attr in (
            "lap_splice_d",
            "hook_d",
            "stirrup_hook_m",
            "tie_wire_kg_per_ton",
            "overhead_profit_pct",
            "vat_pct",
        ):
            if attr in data:
                setattr(settings, attr, float(data[attr]))
        if "apply_vat" in data:
            settings.apply_vat = bool(data["apply_vat"])
        return settings


@dataclass
class FootingItem:
    """Footing, pile, lean concrete, sand bed, and earthwork item."""

    code: str = "F1"
    description: str = "ฐานรากแผ่/ฐานรากเสาเข็ม"
    count: int = 1
    width_m: float = 1.20
    length_m: float = 1.20
    thickness_m: float = 0.35
    excav_depth_m: float = 1.50
    excav_working_space_m: float = 0.30  # extra space around footing perimeter
    lean_thick_m: float = 0.05
    sand_thick_m: float = 0.10
    pile_enabled: bool = False
    pile_type: str = "เสาเข็มไอ I-22"
    pile_count_per_footing: int = 1
    pile_length_m: float = 18.0
    rebar_x_size: str = "DB12"
    rebar_x_spacing_m: float = 0.15
    rebar_y_size: str = "DB12"
    rebar_y_spacing_m: float = 0.15
    rebar_layers: int = 1  # 1 = bottom mat only, 2 = top & bottom mat
    concrete_cover_m: float = 0.075
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "FootingItem":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class ColumnItem:
    """RC Column or Pedestal item."""

    code: str = "C1"
    floor_level: str = "ชั้น 1"
    description: str = "เสา คสล."
    count: int = 1
    width_m: float = 0.20
    depth_m: float = 0.20
    height_m: float = 3.20
    main_bar_size: str = "DB12"
    main_bar_count: int = 4
    main_bar2_size: str = ""  # optional secondary main bar
    main_bar2_count: int = 0
    stirrup_size: str = "RB6"
    stirrup_spacing_m: float = 0.15
    has_inner_tie: bool = False
    include_lap_splice: bool = True
    include_footing_dowel: bool = False
    dowel_hook_m: float = 0.40
    concrete_cover_m: float = 0.03
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ColumnItem":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class BeamItem:
    """RC Beam item."""

    code: str = "B1"
    floor_level: str = "ชั้น 1"
    description: str = "คาน คสล."
    count: int = 1
    width_m: float = 0.20
    depth_m: float = 0.40
    length_m: float = 4.00
    top_bar_size: str = "DB12"
    top_bar_count: int = 2
    bot_bar_size: str = "DB12"
    bot_bar_count: int = 2
    extra_top_size: str = "DB12"
    extra_top_count: int = 0
    extra_top_ratio: float = 0.40  # fraction of beam span (e.g. 2 * L/5 = 0.40)
    extra_bot_size: str = "DB12"
    extra_bot_count: int = 0
    extra_bot_ratio: float = 0.60  # mid-span extra bottom bar ratio
    side_bar_size: str = ""
    side_bar_count: int = 0
    stirrup_size: str = "RB6"
    stirrup_spacing_m: float = 0.15
    include_bottom_formwork: bool = True
    concrete_cover_m: float = 0.03
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "BeamItem":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class SlabItem:
    """RC Cast-in-place slab or Precast concrete plank slab."""

    code: str = "S1"
    floor_level: str = "ชั้น 1"
    description: str = "พื้น คสล. หล่อในที่"
    slab_type: str = "cast_in_place"  # "cast_in_place" | "precast_plank"
    count: int = 1
    width_m: float = 3.00
    length_m: float = 4.00
    thickness_m: float = 0.10
    area_override_m2: float = 0.0  # >0 if imported directly from CAD/PDF area takeoff
    # For cast_in_place
    rebar_x_size: str = "RB9"
    rebar_x_spacing_m: float = 0.15
    rebar_y_size: str = "RB9"
    rebar_y_spacing_m: float = 0.15
    rebar_layers: int = 1  # 1 = single mesh, 2 = top + bottom mesh
    # For precast_plank
    topping_thick_m: float = 0.05
    wiremesh_type: str = "WM4-200"
    include_bottom_formwork: bool = True  # false for slab-on-ground
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def effective_area_m2(self) -> float:
        if self.area_override_m2 > 0:
            return self.area_override_m2
        return self.width_m * self.length_m

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "SlabItem":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class StairItem:
    """RC Stair flight and landing item."""

    code: str = "ST1"
    description: str = "บันได คสล. ชั้น 1-2"
    count: int = 1
    stair_width_m: float = 1.20
    flight_run_m: float = 3.25  # horizontal projection of inclined flight
    flight_rise_m: float = 2.80  # vertical height of flight
    waist_thick_m: float = 0.15
    num_risers: int = 16
    landing_area_m2: float = 2.40
    landing_thick_m: float = 0.15
    main_bar_size: str = "DB12"
    main_bar_spacing_m: float = 0.15
    dist_bar_size: str = "RB9"
    dist_bar_spacing_m: float = 0.20
    double_layer: bool = True
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "StairItem":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class SteelRoofItem:
    """Structural steel roof member or roofing sheet / fascia item."""

    code: str = "RF1"
    member_type: str = "จันทัน/โครงถัก"  # จันทัน/โครงถัก, แป, อะเส/ขื่อ, เชิงชาย, วัสดุมุงหลังคา
    description: str = "จันทันเหล็กตัวซี"
    profile_name: str = "C 100x50x20x2.3"
    count: int = 1
    length_m: float = 6.00
    area_m2: float = 0.0  # used when member_type == "วัสดุมุงหลังคา"
    paint_coats: int = 2
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "SteelRoofItem":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class TakeoffMeasurement:
    """Measurement recorded on the PDF/Image on-screen takeoff canvas."""

    label: str = "M1"
    kind: str = "distance"  # "distance" | "area" | "count"
    value: float = 0.0
    unit: str = "ม."
    plan_file: str = ""
    page_index: int = 0
    sheet_role: str = "plan"  # "plan" | "section" | "detail"
    target_category: str = ""
    points: List[Tuple[float, float]] = field(default_factory=list)
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "TakeoffMeasurement":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        if "points" in valid:
            valid["points"] = [tuple(pt) for pt in valid["points"]]
        return cls(**valid)


@dataclass
class BOQLineItem:
    """Aggregated BOQ line item ready for pricing and export."""

    item_no: str
    category: str
    price_key: str
    description: str
    quantity: float
    unit: str
    material_unit_price: float
    labor_unit_price: float
    remarks: str = ""

    @property
    def material_total(self) -> float:
        return self.quantity * self.material_unit_price

    @property
    def labor_total(self) -> float:
        return self.quantity * self.labor_unit_price

    @property
    def total_price(self) -> float:
        return self.material_total + self.labor_total


@dataclass
class PlanAttachment:
    """Reference to an architectural/structural drawing sheet attached to the project."""

    filepath: str
    filename: str
    file_type: str  # "pdf" | "image" | "cad"
    sheet_role: str = "plan"  # "plan" | "section" | "detail"
    page_range: str = "1"  # e.g. "1-2", "3", "4-6"
    summary: str = ""
    unit_scale_to_m: float = 1.0
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "PlanAttachment":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class Project:
    """Top-level StructBOQ project document."""

    info: ProjectInfo = field(default_factory=ProjectInfo)
    settings: ProjectSettings = field(default_factory=ProjectSettings)
    attached_plans: List[PlanAttachment] = field(default_factory=list)
    takeoff_command: str = ""
    estimation_command: str = ""
    enabled_categories: List[str] = field(
        default_factory=lambda: ["footing", "column", "beam", "slab_stair", "steel_roof"]
    )
    is_takeoff_started: bool = False
    is_estimated: bool = False
    footings: List[FootingItem] = field(default_factory=list)
    columns: List[ColumnItem] = field(default_factory=list)
    beams: List[BeamItem] = field(default_factory=list)
    slabs: List[SlabItem] = field(default_factory=list)
    stairs: List[StairItem] = field(default_factory=list)
    steel_roofs: List[SteelRoofItem] = field(default_factory=list)
    measurements: List[TakeoffMeasurement] = field(default_factory=list)
    # Optional per-BOQ-line price overrides keyed by unique line key
    price_overrides: Dict[str, Tuple[float, float]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "schema_version": 3,
            "info": self.info.to_dict(),
            "settings": self.settings.to_dict(),
            "attached_plans": [x.to_dict() for x in self.attached_plans],
            "takeoff_command": self.takeoff_command,
            "estimation_command": self.estimation_command,
            "enabled_categories": list(self.enabled_categories),
            "is_takeoff_started": self.is_takeoff_started,
            "is_estimated": self.is_estimated,
            "footings": [x.to_dict() for x in self.footings],
            "columns": [x.to_dict() for x in self.columns],
            "beams": [x.to_dict() for x in self.beams],
            "slabs": [x.to_dict() for x in self.slabs],
            "stairs": [x.to_dict() for x in self.stairs],
            "steel_roofs": [x.to_dict() for x in self.steel_roofs],
            "measurements": [x.to_dict() for x in self.measurements],
            "price_overrides": {k: list(v) for k, v in self.price_overrides.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        has_elements = any(
            data.get(k) for k in ("footings", "columns", "beams", "slabs", "stairs", "steel_roofs")
        )
        return cls(
            info=ProjectInfo.from_dict(data.get("info", {})),
            settings=ProjectSettings.from_dict(data.get("settings", {})),
            attached_plans=[PlanAttachment.from_dict(x) for x in data.get("attached_plans", [])],
            takeoff_command=str(data.get("takeoff_command", "")),
            estimation_command=str(data.get("estimation_command", "")),
            enabled_categories=list(
                data.get(
                    "enabled_categories",
                    ["footing", "column", "beam", "slab_stair", "steel_roof"],
                )
            ),
            is_takeoff_started=bool(data.get("is_takeoff_started", has_elements)),
            is_estimated=bool(data.get("is_estimated", has_elements)),
            footings=[FootingItem.from_dict(x) for x in data.get("footings", [])],
            columns=[ColumnItem.from_dict(x) for x in data.get("columns", [])],
            beams=[BeamItem.from_dict(x) for x in data.get("beams", [])],
            slabs=[SlabItem.from_dict(x) for x in data.get("slabs", [])],
            stairs=[StairItem.from_dict(x) for x in data.get("stairs", [])],
            steel_roofs=[SteelRoofItem.from_dict(x) for x in data.get("steel_roofs", [])],
            measurements=[TakeoffMeasurement.from_dict(x) for x in data.get("measurements", [])],
            price_overrides={
                k: (float(v[0]), float(v[1]))
                for k, v in data.get("price_overrides", {}).items()
            },
        )
