"""Project persistence (.stq JSON format) and sample Thai RC house project."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from .models import (
    BeamItem,
    ColumnItem,
    FootingItem,
    Project,
    ProjectInfo,
    SlabItem,
    StairItem,
    SteelRoofItem,
)

PROJECT_FILE_EXT = ".stq"


def save_project(project: Project, filepath: Union[str, Path]) -> Path:
    """Save project to a UTF-8 JSON (.stq) file."""
    path = Path(filepath)
    if path.suffix.lower() != PROJECT_FILE_EXT:
        path = path.with_suffix(PROJECT_FILE_EXT)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(filepath: Union[str, Path]) -> Project:
    """Load project from a .stq JSON file."""
    path = Path(filepath)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def create_sample_project() -> Project:
    """Create a realistic sample 2-story Thai RC residential house project."""
    project = Project(
        info=ProjectInfo(
            name="บ้านพักอาศัย คสล. 2 ชั้น (ตัวอย่าง)",
            owner="คุณสมชาย ใจดี",
            location="กรุงเทพมหานคร",
            estimator="วิศวกรประมาณราคา",
            concrete_grade="240 ksc (Cube)",
            notes="แบบตัวอย่างสำหรับทดสอบถอดแบบโครงสร้างและประมาณราคา BOQ ครบทุกหมวด",
        ),
        takeoff_command="ถอดแบบโครงสร้างบ้านพักอาศัย คสล. 2 ชั้น (ฐานรากเข็ม I-22, เสา-คาน, พื้นสำเร็จรูป + ห้องน้ำหล่อในที่, บันได, โครงหลังคาเหล็ก)",
        estimation_command="ประเมินราคา BOQ งานโครงสร้างรวมค่าวัสดุ + ค่าแรง + ค่าดำเนินการ 10% + VAT 7%",
        is_takeoff_started=True,
        is_estimated=True,
    )

    project.footings = [
        FootingItem(
            code="F1",
            description="ฐานรากเสาเข็มคู่ (หลัก)",
            count=8,
            width_m=1.20,
            length_m=1.20,
            thickness_m=0.45,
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
            notes="เสาเข็มตอก I-22 ยาว 18 ม.",
        ),
        FootingItem(
            code="F2",
            description="ฐานรากเสาเข็มเดี่ยว (ชายคา/ระเบียง)",
            count=4,
            width_m=0.90,
            length_m=0.90,
            thickness_m=0.40,
            excav_depth_m=1.30,
            excav_working_space_m=0.25,
            lean_thick_m=0.05,
            sand_thick_m=0.10,
            pile_enabled=True,
            pile_type="เสาเข็มไอ I-22",
            pile_count_per_footing=1,
            pile_length_m=18.0,
            rebar_x_size="DB12",
            rebar_x_spacing_m=0.15,
            rebar_y_size="DB12",
            rebar_y_spacing_m=0.15,
            rebar_layers=1,
        ),
    ]

    project.columns = [
        ColumnItem(
            code="C1-ตอม่อ",
            floor_level="ตอม่อ",
            description="เสาตอม่อ คสล.",
            count=12,
            width_m=0.25,
            depth_m=0.25,
            height_m=1.20,
            main_bar_size="DB16",
            main_bar_count=4,
            stirrup_size="RB9",
            stirrup_spacing_m=0.15,
            include_lap_splice=True,
            include_footing_dowel=True,
            dowel_hook_m=0.45,
        ),
        ColumnItem(
            code="C1",
            floor_level="ชั้น 1",
            description="เสา คสล. ชั้น 1",
            count=12,
            width_m=0.20,
            depth_m=0.20,
            height_m=3.20,
            main_bar_size="DB16",
            main_bar_count=4,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
            include_lap_splice=True,
        ),
        ColumnItem(
            code="C2",
            floor_level="ชั้น 2",
            description="เสา คสล. ชั้น 2",
            count=12,
            width_m=0.20,
            depth_m=0.20,
            height_m=3.00,
            main_bar_size="DB12",
            main_bar_count=4,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
            include_lap_splice=False,
        ),
    ]

    project.beams = [
        BeamItem(
            code="GB1",
            floor_level="คานคอดิน",
            description="คานคอดินหลัก (ช่วงละ 4.00 ม.)",
            count=16,
            width_m=0.20,
            depth_m=0.40,
            length_m=4.00,
            top_bar_size="DB16",
            top_bar_count=2,
            bot_bar_size="DB16",
            bot_bar_count=3,
            extra_top_size="DB16",
            extra_top_count=1,
            extra_top_ratio=0.40,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
            include_bottom_formwork=False,
            notes="คิดแยกทีละคาน ยาว 4.00 ม. × 16 คาน = 64.00 ม.",
        ),
        BeamItem(
            code="B2",
            floor_level="ชั้น 2",
            description="คานพื้นชั้น 2 ช่วงมาตรฐาน (4.00 ม.)",
            count=10,
            width_m=0.20,
            depth_m=0.40,
            length_m=4.00,
            top_bar_size="DB16",
            top_bar_count=2,
            bot_bar_size="DB16",
            bot_bar_count=3,
            extra_top_size="DB12",
            extra_top_count=2,
            extra_top_ratio=0.40,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
            include_bottom_formwork=True,
            notes="คิดแยกทีละคาน ยาว 4.00 ม. × 10 คาน = 40.00 ม.",
        ),
        BeamItem(
            code="B3",
            floor_level="ชั้น 2",
            description="คานพื้นชั้น 2 ช่วงยาวโถงรับแขก (7.00 ม.)",
            count=4,
            width_m=0.20,
            depth_m=0.45,
            length_m=7.00,
            top_bar_size="DB16",
            top_bar_count=2,
            bot_bar_size="DB16",
            bot_bar_count=3,
            extra_top_size="DB16",
            extra_top_count=2,
            extra_top_ratio=0.35,
            stirrup_size="RB6",
            stirrup_spacing_m=0.15,
            include_bottom_formwork=True,
            notes="คานช่วงยาว 7.00 ม. × 4 คาน (เศษ ~2.6 ม. นำไปใช้กับเสาตอม่อ/ฐานรากได้)",
        ),
        BeamItem(
            code="RB1",
            floor_level="หลังคา",
            description="คานรัดหัวเสา (ช่วงละ 4.00 ม.)",
            count=14,
            width_m=0.15,
            depth_m=0.35,
            length_m=4.00,
            top_bar_size="DB12",
            top_bar_count=2,
            bot_bar_size="DB12",
            bot_bar_count=2,
            stirrup_size="RB6",
            stirrup_spacing_m=0.20,
            include_bottom_formwork=True,
            notes="คิดแยกทีละคาน ยาว 4.00 ม. × 14 คาน = 56.00 ม.",
        ),
    ]

    project.slabs = [
        SlabItem(
            code="PS1",
            floor_level="ชั้น 1",
            description="พื้นแผ่นสำเร็จรูป ชั้น 1 + เททับหน้า",
            slab_type="precast_plank",
            count=1,
            width_m=8.0,
            length_m=10.0,
            thickness_m=0.05,
            topping_thick_m=0.05,
            wiremesh_type="WM4-200",
            include_bottom_formwork=False,
        ),
        SlabItem(
            code="S1",
            floor_level="ชั้น 1-2",
            description="พื้นห้องน้ำ คสล. หล่อในที่ (กันซึม)",
            slab_type="cast_in_place",
            count=2,
            width_m=2.0,
            length_m=3.0,
            thickness_m=0.12,
            rebar_x_size="DB12",
            rebar_x_spacing_m=0.15,
            rebar_y_size="DB12",
            rebar_y_spacing_m=0.15,
            rebar_layers=2,
            include_bottom_formwork=True,
        ),
        SlabItem(
            code="PS2",
            floor_level="ชั้น 2",
            description="พื้นแผ่นสำเร็จรูป ชั้น 2 + เททับหน้า",
            slab_type="precast_plank",
            count=1,
            width_m=8.0,
            length_m=9.5,
            thickness_m=0.05,
            topping_thick_m=0.05,
            wiremesh_type="WM4-200",
            include_bottom_formwork=False,
        ),
    ]

    project.stairs = [
        StairItem(
            code="ST1",
            description="บันได คสล. หลัก ชั้น 1-2",
            count=1,
            stair_width_m=1.10,
            flight_run_m=3.75,
            flight_rise_m=3.00,
            waist_thick_m=0.15,
            num_risers=16,
            landing_area_m2=2.20,
            landing_thick_m=0.15,
            main_bar_size="DB12",
            main_bar_spacing_m=0.15,
            dist_bar_size="RB9",
            dist_bar_spacing_m=0.20,
            double_layer=True,
        )
    ]

    project.steel_roofs = [
        SteelRoofItem(
            code="RF-TR1",
            member_type="จันทัน/โครงถัก",
            description="จันทันเหล็กตัวซีคู่",
            profile_name="2C 125x50x20x3.2",
            count=14,
            length_m=5.80,
            paint_coats=2,
        ),
        SteelRoofItem(
            code="RF-TB1",
            member_type="อะเส/ขื่อ",
            description="อะเสเหล็กกล่อง",
            profile_name="BOX 100x50x3.2",
            count=1,
            length_m=48.0,
            paint_coats=2,
        ),
        SteelRoofItem(
            code="RF-P1",
            member_type="แป",
            description="แปเหล็กตัวซี @1.00 ม.",
            profile_name="C 100x50x20x2.3",
            count=18,
            length_m=11.5,
            paint_coats=2,
        ),
        SteelRoofItem(
            code="RF-FS1",
            member_type="เชิงชาย",
            description="ไม้เชิงชายรอบหลังคา",
            profile_name="",
            count=1,
            length_m=44.0,
            paint_coats=0,
        ),
        SteelRoofItem(
            code="RF-SH1",
            member_type="วัสดุมุงหลังคา",
            description="หลังคาเมทัลชีท PU Foam หนา 0.40 มม.",
            profile_name="",
            count=1,
            length_m=0.0,
            area_m2=135.0,
            paint_coats=0,
        ),
    ]

    return project
