"""Structural quantity takeoff calculation engines and BOQ aggregator."""

from .beam import BeamResult, calculate_beam
from .boq_engine import BOQSummary, RebarSummaryRow, SteelSummaryRow, calculate_project_boq
from .column import ColumnResult, calculate_column
from .footing import FootingResult, calculate_footing
from .rebar_3d import ConcreteBox3D, Rebar3DModel, RebarGroup3D, build_rebar_3d_model
from .rebar_cutting import (
    CutDemand,
    CuttingPatternGroup,
    OffcutReuseRecord,
    PlacedCut,
    ProjectCuttingReport,
    RebarSizeCuttingSummary,
    StockBarPlan,
    extract_project_cut_demands,
    optimize_project_rebar_cutting,
    optimize_rebar_size_cutting,
)
from .slab_stair import SlabResult, StairResult, calculate_slab, calculate_stair
from .steel_roof import SteelRoofResult, calculate_steel_roof

__all__ = [
    "FootingResult",
    "calculate_footing",
    "ColumnResult",
    "calculate_column",
    "BeamResult",
    "calculate_beam",
    "SlabResult",
    "StairResult",
    "calculate_slab",
    "calculate_stair",
    "SteelRoofResult",
    "calculate_steel_roof",
    "RebarSummaryRow",
    "SteelSummaryRow",
    "BOQSummary",
    "calculate_project_boq",
    "ConcreteBox3D",
    "RebarGroup3D",
    "Rebar3DModel",
    "build_rebar_3d_model",
    "CutDemand",
    "PlacedCut",
    "StockBarPlan",
    "CuttingPatternGroup",
    "OffcutReuseRecord",
    "RebarSizeCuttingSummary",
    "ProjectCuttingReport",
    "extract_project_cut_demands",
    "optimize_rebar_size_cutting",
    "optimize_project_rebar_cutting",
]
