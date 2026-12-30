"""Unit tests for 10m Rebar Cutting Stock Optimizer, no-splice offcut rules, and per-unit takeoff."""

from __future__ import annotations

import unittest

from structboq.core.models import BeamItem, ProjectSettings
from structboq.core.storage import create_sample_project
from structboq.engines import (
    CutDemand,
    build_rebar_3d_model,
    calculate_beam,
    calculate_project_boq,
    optimize_project_rebar_cutting,
    optimize_rebar_size_cutting,
)


class TestRebarCuttingStock(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = ProjectSettings()

    def test_no_illegal_offcut_splice_9m_5m_1m_example(self) -> None:
        """Exact user scenario: cutting 9m leaves 1m offcut which CANNOT be spliced to make 5m;
        instead 1m is reused for the 1m piece, and 5m takes a second full 10m bar leaving 5m."""
        demands = [
            CutDemand(
                bar_size="DB16",
                element_code="B-LONG",
                element_label="คานยาวพิเศษ B-LONG",
                role_name="เหล็กหลัก 9 ม.",
                cut_length_m=9.0,
                qty_per_unit=1,
                unit_count=1,
                total_qty=1,
            ),
            CutDemand(
                bar_size="DB16",
                element_code="B-MID",
                element_label="คานช่วงกลาง B-MID",
                role_name="เหล็กหลัก 5 ม.",
                cut_length_m=5.0,
                qty_per_unit=1,
                unit_count=1,
                total_qty=1,
            ),
            CutDemand(
                bar_size="DB16",
                element_code="D-SHORT",
                element_label="เหล็กหนวดกุ้ง/จุดสั้น D-SHORT",
                role_name="เหล็กสั้น 1 ม.",
                cut_length_m=1.0,
                qty_per_unit=1,
                unit_count=1,
                total_qty=1,
            ),
        ]
        res = optimize_rebar_size_cutting("DB16", demands, self.settings)
        wpm = self.settings.rebar_specs["DB16"].weight_per_m  # 1.578 kg/m

        # Must require 2 full 10m bars (20.0 m), NOT ceil(15/10) = 2 with illegal splice
        self.assertEqual(res.full_bars_count, 2)
        self.assertAlmostEqual(res.full_bars_length_m, 20.0, places=4)
        self.assertAlmostEqual(res.net_length_m, 15.0, places=4)
        self.assertAlmostEqual(res.leftover_length_m, 5.0, places=4)
        self.assertAlmostEqual(res.full_bars_weight_kg, 20.0 * wpm, places=3)
        self.assertAlmostEqual(res.net_weight_kg, 15.0 * wpm, places=3)
        self.assertAlmostEqual(res.leftover_weight_kg, 5.0 * wpm, places=3)

        # Bar 1 must pack 9.0m + 1.0m (1.0m marked as reused_from_offcut=True), 0m leftover
        bar1 = res.bars[0]
        self.assertEqual(len(bar1.cuts), 2)
        self.assertAlmostEqual(bar1.cuts[0].length_m, 9.0, places=4)
        self.assertFalse(bar1.cuts[0].reused_from_offcut)
        self.assertAlmostEqual(bar1.cuts[1].length_m, 1.0, places=4)
        self.assertTrue(bar1.cuts[1].reused_from_offcut)
        self.assertAlmostEqual(bar1.leftover_m, 0.0, places=4)
        self.assertEqual(bar1.leftover_status, "none")

        # Bar 2 must hold 5.0m with 5.0m leftover marked as usable_offcut
        bar2 = res.bars[1]
        self.assertEqual(len(bar2.cuts), 1)
        self.assertAlmostEqual(bar2.cuts[0].length_m, 5.0, places=4)
        self.assertAlmostEqual(bar2.leftover_m, 5.0, places=4)
        self.assertEqual(bar2.leftover_status, "usable_offcut")
        self.assertTrue(len(bar2.leftover_tag) > 0)

        # Reuse tracking record exists for the 1.0m offcut
        self.assertEqual(res.reused_offcut_pieces, 1)
        self.assertAlmostEqual(res.reused_offcut_length_m, 1.0, places=4)
        self.assertEqual(len(res.reuse_records), 1)

    def test_beam_per_unit_calculation_4m_times_10(self) -> None:
        """Beam 4.0m x 10 beams must calculate 1 beam first and scale linearly x 10."""
        beam_1 = BeamItem(
            code="B2",
            count=1,
            width_m=0.20,
            depth_m=0.40,
            length_m=4.0,
            top_bar_size="DB16",
            top_bar_count=2,
            bot_bar_size="DB16",
            bot_bar_count=3,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
        )
        beam_10 = BeamItem(
            code="B2",
            count=10,
            width_m=0.20,
            depth_m=0.40,
            length_m=4.0,
            top_bar_size="DB16",
            top_bar_count=2,
            bot_bar_size="DB16",
            bot_bar_count=3,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
        )
        r1 = calculate_beam(beam_1, self.settings)
        r10 = calculate_beam(beam_10, self.settings)

        self.assertAlmostEqual(r10.total_length_m, r1.total_length_m * 10, places=4)
        self.assertAlmostEqual(r10.concrete_m3, r1.concrete_m3 * 10, places=4)
        self.assertAlmostEqual(r10.formwork_m2, r1.formwork_m2 * 10, places=4)
        self.assertAlmostEqual(r10.total_rebar_net_kg, r1.total_rebar_net_kg * 10, places=4)

        # 3D model formula explicitly shows 1-beam step and x 10-beam step
        m10 = build_rebar_3d_model(beam_10, self.settings)
        self.assertTrue(any("1 คาน" in note for note in m10.general_notes))
        self.assertTrue(any("รวม 10 คาน" in note for note in m10.general_notes))
        for g in m10.rebar_groups:
            self.assertTrue(any("คิดที่ 1 คาน" in s for s in g.formula_steps))
            self.assertTrue(any("10 คาน" in s for s in g.formula_steps))

    def test_sample_project_full_bar_and_leftover_invariants(self) -> None:
        """Sample project cutting report must satisfy exact conservation laws and match BOQ."""
        project = create_sample_project()
        rep = optimize_project_rebar_cutting(project)
        boq = calculate_project_boq(project)

        self.assertGreater(rep.total_full_bars, 0)
        self.assertAlmostEqual(
            rep.total_full_bars_length_m,
            rep.total_net_length_m + rep.total_leftover_length_m,
            places=3,
        )
        self.assertAlmostEqual(
            rep.total_full_bars_weight_kg,
            rep.total_net_weight_kg + rep.total_leftover_weight_kg,
            places=2,
        )
        self.assertAlmostEqual(
            rep.total_leftover_length_m,
            rep.total_usable_offcut_length_m + rep.total_scrap_length_m,
            places=3,
        )
        # Project BOQ totals match cutting report totals identically
        self.assertEqual(boq.total_rebar_full_bars, rep.total_full_bars)
        self.assertAlmostEqual(boq.total_rebar_gross_kg, rep.total_full_bars_weight_kg, places=2)
        self.assertAlmostEqual(boq.total_rebar_net_kg, rep.total_net_weight_kg, places=2)
        self.assertAlmostEqual(boq.total_rebar_leftover_m, rep.total_leftover_length_m, places=2)
        self.assertAlmostEqual(boq.total_rebar_leftover_kg, rep.total_leftover_weight_kg, places=2)

        # Offcuts from 7m/4m beams must be reused automatically in shorter elements
        self.assertGreater(rep.total_reused_pieces, 0)
        self.assertGreater(rep.total_reused_length_m, 0.0)


if __name__ == "__main__":
    unittest.main()
