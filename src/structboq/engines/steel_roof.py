"""Structural steel roof, paint, fascia, and roofing sheet calculation engine."""

from __future__ import annotations

from dataclasses import dataclass
import math

from ..core.models import ProjectSettings, SteelRoofItem


@dataclass
class SteelRoofResult:
    """Detailed takeoff quantities for one SteelRoofItem."""

    code: str
    member_type: str
    description: str
    profile_name: str
    count: int
    total_length_m: float = 0.0
    net_weight_kg: float = 0.0
    gross_weight_kg: float = 0.0
    standard_bars_6m: int = 0
    paint_area_m2: float = 0.0
    roof_sheet_net_m2: float = 0.0
    roof_sheet_gross_m2: float = 0.0
    fascia_length_m: float = 0.0


def calculate_steel_roof(item: SteelRoofItem, settings: ProjectSettings) -> SteelRoofResult:
    """Calculate structural steel weight, 6m bars, paint area, fascia, or roof sheet area."""
    n = max(0, int(item.count))
    total_length_m = max(0.0, float(item.length_m)) * n

    steel_waste = settings.waste_pct.get("structural_steel", 5.0)
    roof_waste = settings.waste_pct.get("roof_sheet", 8.0)

    if item.member_type == "วัสดุมุงหลังคา":
        net_area = max(0.0, float(item.area_m2)) * n
        gross_area = net_area * (1.0 + roof_waste / 100.0)
        return SteelRoofResult(
            code=item.code,
            member_type=item.member_type,
            description=item.description,
            profile_name="",
            count=n,
            roof_sheet_net_m2=net_area,
            roof_sheet_gross_m2=gross_area,
        )

    if item.member_type == "เชิงชาย":
        return SteelRoofResult(
            code=item.code,
            member_type=item.member_type,
            description=item.description,
            profile_name="",
            count=n,
            total_length_m=total_length_m,
            fascia_length_m=total_length_m,
        )

    spec = settings.get_steel(item.profile_name)
    if spec and total_length_m > 0:
        net_kg = total_length_m * spec.weight_per_m
        gross_kg = net_kg * (1.0 + steel_waste / 100.0)
        gross_len = total_length_m * (1.0 + steel_waste / 100.0)
        bars_6m = math.ceil(gross_len / max(0.1, spec.standard_length_m))
        paint_m2 = (
            total_length_m * spec.surface_area_per_m if item.paint_coats > 0 else 0.0
        )
    else:
        net_kg = 0.0
        gross_kg = 0.0
        bars_6m = 0
        paint_m2 = 0.0

    return SteelRoofResult(
        code=item.code,
        member_type=item.member_type,
        description=item.description,
        profile_name=item.profile_name,
        count=n,
        total_length_m=total_length_m,
        net_weight_kg=net_kg,
        gross_weight_kg=gross_kg,
        standard_bars_6m=bars_6m,
        paint_area_m2=paint_m2,
    )
