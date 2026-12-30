"""Unit tests for StructBOQ calculation engines, standards, BOQ aggregation, and .stq storage."""

from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest

from structboq.core.models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    Project,
    ProjectSettings,
    SlabItem,
    StairItem,
    SteelRoofItem,
)
from structboq.core.storage import create_sample_project, load_project, save_project
from structboq.engines import (
    calculate_beam,
    calculate_column,
    calculate_footing,
    calculate_project_boq,
    calculate_slab,
    calculate_stair,
    calculate_steel_roof,
)


class TestStructuralCalculations(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = ProjectSettings()

    def test_footing_calculation(self) -> None:
        item = FootingItem(
            code="F1",
            count=4,
            width_m=1.20,
            length_m=1.20,
            thickness_m=0.40,
            excav_depth_m=1.50,
            excav_working_space_m=0.30,
            lean_thick_m=0.05,
            sand_thick_m=0.10,
            pile_enabled=True,
            pile_type="เสาเข็มไอ I-22",
            pile_count_per_footing=2,
            pile_length_m=18.0,
            rebar_x_size="DB16",
            rebar_x_spacing_m=0.15,
            rebar_y_size="DB16",
            rebar_y_spacing_m=0.15,
            rebar_layers=1,
            concrete_cover_m=0.075,
        )
        res = calculate_footing(item, self.settings)

        # Concrete: 1.2 * 1.2 * 0.4 * 4 = 2.304 m3
        self.assertAlmostEqual(res.concrete_m3, 2.304, places=4)
        # Formwork: 2 * (1.2 + 1.2) * 0.4 * 4 = 7.68 m2
        self.assertAlmostEqual(res.formwork_m2, 7.68, places=4)
        # Excavation: (1.2 + 0.6)^2 * 1.5 * 4 = 19.44 m3
        self.assertAlmostEqual(res.excavation_m3, 19.44, places=4)
        # Piles: 4 * 2 = 8 piles, 144 m
        self.assertEqual(res.pile_count_total, 8)
        self.assertAlmostEqual(res.pile_length_total_m, 144.0, places=4)
        # Rebar: eff = 1.05m, bars = floor(1.05/0.15)+1 = 8 each way
        # hook_v = 0.40 - 0.15 = 0.25 => cut = 1.05 + 0.50 = 1.55m
        # total_len = (8 + 8) * 1.55 * 4 = 99.2m
        self.assertAlmostEqual(res.rebar_lengths_m["DB16"], 99.2, places=3)
        self.assertAlmostEqual(res.total_rebar_net_kg, 99.2 * 1.578, places=3)

    def test_column_calculation(self) -> None:
        item = ColumnItem(
            code="C1",
            count=2,
            width_m=0.20,
            depth_m=0.20,
            height_m=3.00,
            main_bar_size="DB16",
            main_bar_count=4,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
            include_lap_splice=True,
            include_footing_dowel=False,
            concrete_cover_m=0.03,
        )
        res = calculate_column(item, self.settings)
        self.assertAlmostEqual(res.concrete_m3, 0.24, places=4)
        self.assertAlmostEqual(res.formwork_m2, 4.80, places=4)
        # Lap = 40 * 0.016 = 0.64m => bar_len = 3.64m * 4 * 2 = 29.12m
        self.assertAlmostEqual(res.rebar_lengths_m["DB16"], 29.12, places=3)
        # Stirrups: floor(3.0/0.15)+1 = 21; perimeter = 2*(0.14+0.14)+0.15 = 0.71m => 21*0.71*2 = 29.82m
        self.assertAlmostEqual(res.rebar_lengths_m["RB6"], 29.82, places=3)

    def test_beam_calculation(self) -> None:
        item = BeamItem(
            code="B1",
            count=1,
            width_m=0.20,
            depth_m=0.40,
            length_m=10.0,
            top_bar_size="DB12",
            top_bar_count=2,
            bot_bar_size="DB12",
            bot_bar_count=3,
            stirrup_size="RB6",
            stirrup_spacing_m=0.20,
            include_bottom_formwork=True,
            concrete_cover_m=0.03,
        )
        res = calculate_beam(item, self.settings)
        self.assertAlmostEqual(res.concrete_m3, 0.80, places=4)
        # Formwork = (2*0.4 + 0.2) * 10 = 10.0 m2
        self.assertAlmostEqual(res.formwork_m2, 10.0, places=4)
        self.assertGreater(res.rebar_lengths_m["DB12"], 50.0)
        self.assertGreater(res.rebar_lengths_m["RB6"], 50.0)

    def test_slab_cast_in_place_and_precast(self) -> None:
        cip = SlabItem(
            code="S1",
            slab_type="cast_in_place",
            count=1,
            width_m=3.0,
            length_m=4.0,
            thickness_m=0.10,
            rebar_x_size="RB9",
            rebar_x_spacing_m=0.20,
            rebar_y_size="RB9",
            rebar_y_spacing_m=0.20,
            rebar_layers=1,
        )
        res_cip = calculate_slab(cip, self.settings)
        self.assertAlmostEqual(res_cip.total_area_m2, 12.0, places=4)
        self.assertAlmostEqual(res_cip.concrete_m3, 1.20, places=4)
        self.assertGreater(res_cip.total_rebar_net_kg, 0.0)

        pre = SlabItem(
            code="PS1",
            slab_type="precast_plank",
            count=1,
            width_m=4.0,
            length_m=5.0,
            thickness_m=0.05,
            topping_thick_m=0.05,
            wiremesh_type="WM4-200",
        )
        res_pre = calculate_slab(pre, self.settings)
        self.assertAlmostEqual(res_pre.precast_plank_m2, 20.0, places=4)
        self.assertAlmostEqual(res_pre.concrete_m3, 1.0, places=4)
        self.assertAlmostEqual(res_pre.wiremesh_m2, 20.0, places=4)

    def test_stair_calculation(self) -> None:
        st = StairItem(
            code="ST1",
            count=1,
            stair_width_m=1.20,
            flight_run_m=3.0,
            flight_rise_m=4.0,
            waist_thick_m=0.15,
            num_risers=16,
            landing_area_m2=2.0,
            landing_thick_m=0.15,
        )
        res = calculate_stair(st, self.settings)
        self.assertAlmostEqual(res.slope_length_m, 5.0, places=4)
        self.assertGreater(res.concrete_m3, 1.0)
        self.assertGreater(res.formwork_m2, 8.0)
        self.assertGreater(res.total_rebar_net_kg, 50.0)

    def test_steel_roof_calculation(self) -> None:
        rafter = SteelRoofItem(
            code="R1",
            member_type="จันทัน/โครงถัก",
            profile_name="C 100x50x20x2.3",
            count=10,
            length_m=6.0,
            paint_coats=2,
        )
        res = calculate_steel_roof(rafter, self.settings)
        self.assertAlmostEqual(res.total_length_m, 60.0, places=4)
        self.assertAlmostEqual(res.net_weight_kg, 60.0 * 4.06, places=3)
        self.assertEqual(res.standard_bars_6m, math.ceil(60.0 * 1.05 / 6.0))
        self.assertAlmostEqual(res.paint_area_m2, 60.0 * 0.46, places=3)

        sheet = SteelRoofItem(
            code="SH1",
            member_type="วัสดุมุงหลังคา",
            profile_name="",
            count=1,
            length_m=0.0,
            area_m2=100.0,
        )
        res_sh = calculate_steel_roof(sheet, self.settings)
        self.assertAlmostEqual(res_sh.roof_sheet_gross_m2, 108.0, places=3)

    def test_sample_project_boq_and_storage_roundtrip(self) -> None:
        project = create_sample_project()
        boq = calculate_project_boq(project)

        self.assertGreater(len(boq.boq_lines), 15)
        self.assertGreater(boq.total_concrete_gross_m3, 25.0)
        self.assertGreater(boq.total_rebar_gross_kg, 2000.0)
        self.assertGreater(boq.total_steel_gross_kg, 1000.0)
        self.assertGreater(boq.grand_total, 500000.0)

        # Verify price override affects grand total
        first_line = boq.boq_lines[0]
        project.price_overrides[first_line.price_key] = (9999.0, 100.0)
        boq_ovr = calculate_project_boq(project)
        self.assertGreater(boq_ovr.grand_total, boq.grand_total)

        # Save / Load .stq roundtrip
        with tempfile.TemporaryDirectory() as tmp:
            saved = save_project(project, Path(tmp) / "house_demo")
            self.assertEqual(saved.suffix, ".stq")
            loaded = load_project(saved)
            self.assertEqual(loaded.info.name, project.info.name)
            self.assertEqual(len(loaded.footings), len(project.footings))
            self.assertEqual(len(loaded.beams), len(project.beams))
            self.assertEqual(loaded.price_overrides, project.price_overrides)
            boq_loaded = calculate_project_boq(loaded)
            self.assertAlmostEqual(boq_loaded.grand_total, boq_ovr.grand_total, places=2)

    def test_rebar_3d_models_match_core_engines(self) -> None:
        from structboq.engines.rebar_3d import build_rebar_3d_model

        project = create_sample_project()
        s = project.settings

        for f in project.footings:
            res = calculate_footing(f, s)
            m = build_rebar_3d_model(f, s)
            self.assertAlmostEqual(m.total_net_weight_kg, res.total_rebar_net_kg, places=2)
            self.assertGreaterEqual(len(m.rebar_groups), 2)
            for g in m.rebar_groups:
                self.assertGreater(len(g.polylines), 0)
                self.assertGreater(len(g.formula_steps), 2)

        for c in project.columns:
            res = calculate_column(c, s)
            m = build_rebar_3d_model(c, s)
            self.assertAlmostEqual(m.total_net_weight_kg, res.total_rebar_net_kg, places=2)
            self.assertGreaterEqual(len(m.rebar_groups), 2)

        for b in project.beams:
            res = calculate_beam(b, s)
            m = build_rebar_3d_model(b, s)
            self.assertAlmostEqual(m.total_net_weight_kg, res.total_rebar_net_kg, places=2)
            self.assertGreaterEqual(len(m.rebar_groups), 3)

        for sl in project.slabs:
            res = calculate_slab(sl, s)
            m = build_rebar_3d_model(sl, s)
            if sl.slab_type == "cast_in_place":
                self.assertAlmostEqual(m.total_net_weight_kg, res.total_rebar_net_kg, places=2)
            else:
                self.assertEqual(len(m.rebar_groups), 1)
                self.assertGreater(len(m.rebar_groups[0].polylines), 0)

        for st in project.stairs:
            res = calculate_stair(st, s)
            m = build_rebar_3d_model(st, s)
            self.assertAlmostEqual(m.total_net_weight_kg, res.total_rebar_net_kg, places=2)
            self.assertEqual(len(m.rebar_groups), 2)


if __name__ == "__main__":
    unittest.main()
