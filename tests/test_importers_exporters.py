"""Unit tests for CAD DXF importer and Excel/HTML BOQ exporters."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import zipfile

from structboq.core.models import PlanAttachment, Project
from structboq.core.storage import create_sample_project, load_project, save_project
from structboq.engines import calculate_project_boq
from structboq.exporters.excel_exporter import export_boq_to_excel
from structboq.exporters.pdf_exporter import build_boq_html, export_boq_to_html
from structboq.importers.cad_importer import (
    auto_map_cad_layers_to_project,
    create_sample_dxf,
    import_cad_file,
)


class TestImportersAndExporters(unittest.TestCase):
    def test_dxf_import_layers_and_units(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dxf_path = create_sample_dxf(Path(tmp) / "plan.dxf")
            res = import_cad_file(dxf_path)

            self.assertAlmostEqual(res.unit_scale_to_m, 1.0, places=5)
            self.assertIn("S-BEAM", res.layers)
            self.assertIn("S-SLAB", res.layers)
            self.assertIn("S-COL", res.layers)
            self.assertIn("S-ROOF", res.layers)

            # 3*8 + 3*10 = 54.0 m
            self.assertAlmostEqual(res.layers["S-BEAM"].total_length_m, 54.0, places=2)
            # 4 bays * (4*5) = 80.0 m2
            self.assertAlmostEqual(res.layers["S-SLAB"].total_area_m2, 80.0, places=2)
            # 9 column blocks
            self.assertEqual(res.layers["S-COL"].insert_count, 9)
            # 6 rafters * 5.5m = 33.0 m
            self.assertAlmostEqual(res.layers["S-ROOF"].total_length_m, 33.0, places=2)

            # Override unit to mm (0.001)
            res_mm = import_cad_file(dxf_path, unit_scale_override=0.001)
            self.assertAlmostEqual(res_mm.layers["S-BEAM"].total_length_m, 0.054, places=4)

    def test_cad_auto_map_and_plan_attachment_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dxf_path = create_sample_dxf(Path(tmp) / "house.dxf")
            res = import_cad_file(dxf_path)
            proj = Project()
            self.assertFalse(proj.is_takeoff_started)
            self.assertFalse(proj.is_estimated)
            proj.attached_plans.extend([
                PlanAttachment(
                    filepath=str(dxf_path),
                    filename=dxf_path.name,
                    file_type="cad",
                    sheet_role="plan",
                    page_range="1-2",
                    summary="4 เลเยอร์",
                ),
                PlanAttachment(
                    filepath="",
                    filename="S-03_section.pdf",
                    file_type="pdf",
                    sheet_role="section",
                    page_range="3",
                    summary="รูปตัด A-A",
                ),
                PlanAttachment(
                    filepath="",
                    filename="S-04_detail.pdf",
                    file_type="pdf",
                    sheet_role="detail",
                    page_range="4-5",
                    summary="แบบขยายฐานราก-เสา-คาน",
                ),
            ])
            proj.takeoff_command = "ถอดแบบคาน เสา พื้น และโครงหลังคาจากแบบ Plan/Section/Detail"
            logs = auto_map_cad_layers_to_project(res, proj)
            proj.is_takeoff_started = True

            self.assertEqual(len(logs), 4)
            self.assertEqual(len(proj.beams), 1)
            self.assertAlmostEqual(proj.beams[0].length_m, 54.0, places=2)
            self.assertEqual(len(proj.columns), 1)
            self.assertEqual(proj.columns[0].count, 9)
            self.assertEqual(len(proj.slabs), 1)
            self.assertAlmostEqual(proj.slabs[0].area_override_m2, 80.0, places=2)
            self.assertEqual(len(proj.steel_roofs), 1)
            self.assertAlmostEqual(proj.steel_roofs[0].length_m, 33.0, places=2)
            self.assertFalse(proj.is_estimated)

            saved = save_project(proj, Path(tmp) / "intake_demo.stq")
            loaded = load_project(saved)
            self.assertTrue(loaded.is_takeoff_started)
            self.assertFalse(loaded.is_estimated)
            self.assertEqual(loaded.takeoff_command, proj.takeoff_command)
            self.assertEqual(len(loaded.attached_plans), 3)
            self.assertEqual([p.sheet_role for p in loaded.attached_plans], ["plan", "section", "detail"])
            self.assertEqual(loaded.attached_plans[2].page_range, "4-5")

    def test_excel_export_valid_xlsx_with_5_sheets(self) -> None:
        project = create_sample_project()
        summary = calculate_project_boq(project)

        with tempfile.TemporaryDirectory() as tmp:
            out = export_boq_to_excel(project, summary, Path(tmp) / "boq_out.xlsx")
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 1000)

            with zipfile.ZipFile(out, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("xl/workbook.xml", names)
                self.assertIn("xl/worksheets/sheet1.xml", names)
                self.assertIn("xl/worksheets/sheet2.xml", names)
                self.assertIn("xl/worksheets/sheet3.xml", names)
                self.assertIn("xl/worksheets/sheet4.xml", names)
                self.assertIn("xl/worksheets/sheet5.xml", names)
                wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
                self.assertIn("สรุป BOQ", wb_xml)
                self.assertIn("สรุปเหล็กเสริม", wb_xml)
                self.assertIn("แผนตัดเหล็ก 10 ม.", wb_xml)

    def test_html_report_generation(self) -> None:
        project = create_sample_project()
        summary = calculate_project_boq(project)
        html_doc = build_boq_html(project, summary)

        self.assertIn("ใบแสดงรายการวัสดุและราคา", html_doc)
        self.assertIn("บ้านพักอาศัย คสล. 2 ชั้น", html_doc)
        self.assertIn("DB16", html_doc)
        self.assertIn("C 100x50x20x2.3", html_doc)
        self.assertIn("เหลือเศษ", html_doc)

        with tempfile.TemporaryDirectory() as tmp:
            out = export_boq_to_html(project, summary, Path(tmp) / "boq.html")
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 3000)

    def test_multipage_pdf_page_classifier_and_ranges(self) -> None:
        from structboq.importers.plan_loader import (
            classify_page_text,
            format_page_ranges,
            parse_page_ranges,
        )

        p1 = classify_page_text("S-01 แบบแปลนโครงสร้างฐานรากและคานคอดิน FOUNDATION PLAN", page_num=1)
        p2 = classify_page_text("S-03 รูปตัดโครงสร้าง A-A SECTION แสดงระดับชั้นและบันได", page_num=3)
        p3 = classify_page_text("S-04 แบบขยายคาน B1-B2 และตารางเสา BEAM SCHEDULE DB16 RB6@0.15", page_num=4)
        p4 = classify_page_text("", page_num=5)  # scanned raster page with no text

        self.assertEqual(p1.detected_role, "plan")
        self.assertEqual(p2.detected_role, "section")
        self.assertEqual(p3.detected_role, "detail")
        self.assertEqual(p4.detected_role, "unknown")
        self.assertFalse(p4.has_text)
        self.assertIn("S-04", p3.title_snippet)

        self.assertEqual(format_page_ranges([1, 2, 3, 5, 7, 8]), "1-3, 5, 7-8")
        self.assertEqual(parse_page_ranges("1-3, 5, 7-8", max_page=10), [1, 2, 3, 5, 7, 8])


if __name__ == "__main__":
    unittest.main()
