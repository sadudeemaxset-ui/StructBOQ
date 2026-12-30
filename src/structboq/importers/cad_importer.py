"""CAD (.DXF / .DWG) importer for extracting structural lengths, areas, and counts by layer.

Uses `ezdxf` when installed for full DXF R12–R2018+ support, with a built-in pure-Python
ASCII DXF parser fallback. Supports `.dwg` automatically when ODA File Converter is
installed on the machine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Dict, List, Optional, Tuple, Union


# Mapping from human-readable drawing unit label to multiplier that converts drawing units -> meters
UNIT_SCALES: Dict[str, float] = {
    "เมตร (m)": 1.0,
    "เซนติเมตร (cm)": 0.01,
    "มิลลิเมตร (mm)": 0.001,
    "ฟุต (ft)": 0.3048,
    "นิ้ว (in)": 0.0254,
}

# DXF $INSUNITS header codes -> scale factor to meters
_INSUNITS_TO_METER: Dict[int, float] = {
    1: 0.0254,  # Inches
    2: 0.3048,  # Feet
    4: 0.001,  # Millimeters
    5: 0.01,  # Centimeters
    6: 1.0,  # Meters
}


@dataclass
class CADLayerSummary:
    """Extracted geometric quantities on a single CAD layer (converted to meters & m²)."""

    layer: str
    entity_count: int = 0
    line_count: int = 0
    polyline_count: int = 0
    closed_polyline_count: int = 0
    circle_count: int = 0
    insert_count: int = 0
    total_length_m: float = 0.0
    total_area_m2: float = 0.0
    block_counts: Dict[str, int] = field(default_factory=dict)


@dataclass
class CADImportResult:
    """Aggregated CAD extraction result grouped by layer."""

    filepath: str
    unit_scale_to_m: float
    detected_unit_label: str
    layers: Dict[str, CADLayerSummary] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    parser_used: str = "ezdxf"


def _polygon_area(pts: List[Tuple[float, float]]) -> float:
    """Compute polygon area using the shoelace formula."""
    if len(pts) < 3:
        return 0.0
    area = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def _polyline_length(pts: List[Tuple[float, float]], closed: bool) -> float:
    if len(pts) < 2:
        return 0.0
    total = 0.0
    for i in range(len(pts) - 1):
        total += math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
    if closed and len(pts) > 2:
        total += math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
    return total


def _scale_to_label(scale: float) -> str:
    for label, val in UNIT_SCALES.items():
        if abs(val - scale) < 1e-6:
            return label
    return f"กำหนดเอง (×{scale:g})"


def _find_oda_converter() -> Optional[str]:
    """Locate ODA File Converter binary if installed (Windows / Linux / macOS)."""
    candidates = [
        shutil.which("ODAFileConverter"),
        shutil.which("ODAFileConverter.exe"),
        r"C:\Program Files\ODA\ODAFileConverter\ODAFileConverter.exe",
        r"C:\Program Files (x86)\ODA\ODAFileConverter\ODAFileConverter.exe",
        "/usr/bin/ODAFileConverter",
        "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    return None


def _convert_dwg_to_dxf(dwg_path: Path, out_dir: Path) -> Path:
    """Convert .dwg to .dxf using ODA File Converter if available."""
    oda = _find_oda_converter()
    if not oda:
        raise RuntimeError(
            "ไฟล์ .DWG เป็นฟอร์แมตเฉพาะของ AutoCAD\n"
            "วิธีนำเข้าแบบรวดเร็ว:\n"
            "1) ในโปรแกรม AutoCAD / GstarCAD / ZWCAD เลือก Save As เป็นไฟล์ .DXF แล้วนำเข้าได้ทันที\n"
            "2) หรือติดตั้ง ODA File Converter (ฟรี) เพื่อให้โปรแกรมแปลง .DWG อัตโนมัติ"
        )
    # ODAFileConverter <Input Folder> <Output Folder> <Version> <Type> <Recurse> <Audit> [Filter]
    cmd = [
        oda,
        str(dwg_path.parent),
        str(out_dir),
        "ACAD2018",
        "DXF",
        "0",
        "1",
        dwg_path.name,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    out_dxf = out_dir / (dwg_path.stem + ".dxf")
    if proc.returncode != 0 or not out_dxf.exists():
        raise RuntimeError(
            f"แปลงไฟล์ DWG ไม่สำเร็จ (ODA exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return out_dxf


def _parse_with_ezdxf(
    dxf_path: Path, unit_scale_override: Optional[float]
) -> CADImportResult:
    import ezdxf  # type: ignore

    doc = ezdxf.readfile(str(dxf_path))
    insunits = int(doc.header.get("$INSUNITS", 0))
    scale = (
        float(unit_scale_override)
        if unit_scale_override is not None
        else _INSUNITS_TO_METER.get(insunits, 1.0)
    )
    warnings: List[str] = []
    if unit_scale_override is None and insunits not in _INSUNITS_TO_METER:
        warnings.append(
            "ไม่พบหน่วยวัด ($INSUNITS) ในไฟล์ DXF — ใช้ค่าเริ่มต้นเป็น 'เมตร (m)' สามารถเปลี่ยนหน่วยได้ด้านบน"
        )

    layers: Dict[str, CADLayerSummary] = {}

    def _get(layer_name: str) -> CADLayerSummary:
        if layer_name not in layers:
            layers[layer_name] = CADLayerSummary(layer=layer_name)
        return layers[layer_name]

    msp = doc.modelspace()
    for ent in msp:
        dxftype = ent.dxftype()
        layer = str(getattr(ent.dxf, "layer", "0"))
        summary = _get(layer)
        summary.entity_count += 1

        if dxftype == "LINE":
            p1 = ent.dxf.start
            p2 = ent.dxf.end
            dist = math.hypot(p2.x - p1.x, p2.y - p1.y) * scale
            summary.line_count += 1
            summary.total_length_m += dist

        elif dxftype == "LWPOLYLINE":
            pts = [(p[0], p[1]) for p in ent.get_points("xy")]
            closed = bool(ent.closed)
            summary.polyline_count += 1
            summary.total_length_m += _polyline_length(pts, closed) * scale
            if closed and len(pts) >= 3:
                summary.closed_polyline_count += 1
                summary.total_area_m2 += _polygon_area(pts) * (scale ** 2)

        elif dxftype == "POLYLINE":
            pts = [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
            closed = bool(ent.is_closed)
            summary.polyline_count += 1
            summary.total_length_m += _polyline_length(pts, closed) * scale
            if closed and len(pts) >= 3:
                summary.closed_polyline_count += 1
                summary.total_area_m2 += _polygon_area(pts) * (scale ** 2)

        elif dxftype == "CIRCLE":
            r = float(ent.dxf.radius) * scale
            summary.circle_count += 1
            summary.total_length_m += 2.0 * math.pi * r
            summary.total_area_m2 += math.pi * (r ** 2)

        elif dxftype == "ARC":
            r = float(ent.dxf.radius) * scale
            a1 = float(ent.dxf.start_angle)
            a2 = float(ent.dxf.end_angle)
            sweep = (a2 - a1) % 360.0
            if sweep == 0:
                sweep = 360.0
            summary.line_count += 1
            summary.total_length_m += r * math.radians(sweep)

        elif dxftype == "INSERT":
            block_name = str(ent.dxf.name)
            summary.insert_count += 1
            summary.block_counts[block_name] = summary.block_counts.get(block_name, 0) + 1

    return CADImportResult(
        filepath=str(dxf_path),
        unit_scale_to_m=scale,
        detected_unit_label=_scale_to_label(scale),
        layers=dict(sorted(layers.items())),
        warnings=warnings,
        parser_used="ezdxf",
    )


def _parse_dxf_ascii_fallback(
    dxf_path: Path, unit_scale_override: Optional[float]
) -> CADImportResult:
    """Zero-dependency ASCII DXF parser supporting HEADER ($INSUNITS) and ENTITIES."""
    lines = dxf_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    pairs: List[Tuple[int, str]] = []
    i = 0
    while i + 1 < len(lines):
        try:
            code = int(lines[i].strip())
        except ValueError:
            i += 1
            continue
        val = lines[i + 1].strip()
        pairs.append((code, val))
        i += 2

    insunits = 0
    section = ""
    in_entities = False
    current_entity: Optional[str] = None
    ent_data: List[Tuple[int, str]] = []
    raw_entities: List[Tuple[str, List[Tuple[int, str]]]] = []

    idx = 0
    while idx < len(pairs):
        code, val = pairs[idx]
        if code == 0 and val == "SECTION":
            if idx + 1 < len(pairs) and pairs[idx + 1][0] == 2:
                section = pairs[idx + 1][1].upper()
                in_entities = section == "ENTITIES"
                idx += 2
                continue
        if code == 0 and val == "ENDSEC":
            if current_entity:
                raw_entities.append((current_entity, ent_data))
                current_entity = None
                ent_data = []
            section = ""
            in_entities = False
            idx += 1
            continue

        if section == "HEADER" and code == 9 and val == "$INSUNITS":
            if idx + 1 < len(pairs) and pairs[idx + 1][0] == 70:
                try:
                    insunits = int(pairs[idx + 1][1])
                except ValueError:
                    pass
                idx += 2
                continue

        if in_entities:
            if code == 0:
                if current_entity:
                    raw_entities.append((current_entity, ent_data))
                current_entity = val.upper()
                ent_data = []
            elif current_entity is not None:
                ent_data.append((code, val))
        idx += 1

    scale = (
        float(unit_scale_override)
        if unit_scale_override is not None
        else _INSUNITS_TO_METER.get(insunits, 1.0)
    )
    warnings: List[str] = []
    if unit_scale_override is None and insunits not in _INSUNITS_TO_METER:
        warnings.append("ไม่พบหน่วยวัด ($INSUNITS) ในไฟล์ DXF — ใช้ค่าเริ่มต้นเป็น 'เมตร (m)'")

    layers: Dict[str, CADLayerSummary] = {}

    def _get(layer_name: str) -> CADLayerSummary:
        if layer_name not in layers:
            layers[layer_name] = CADLayerSummary(layer=layer_name)
        return layers[layer_name]

    for etype, data in raw_entities:
        layer = "0"
        for c, v in data:
            if c == 8:
                layer = v
                break
        summary = _get(layer)
        summary.entity_count += 1

        if etype == "LINE":
            vals = {c: v for c, v in data}
            x1 = float(vals.get(10, 0.0))
            y1 = float(vals.get(20, 0.0))
            x2 = float(vals.get(11, 0.0))
            y2 = float(vals.get(21, 0.0))
            summary.line_count += 1
            summary.total_length_m += math.hypot(x2 - x1, y2 - y1) * scale

        elif etype == "LWPOLYLINE":
            pts: List[Tuple[float, float]] = []
            cur_x: Optional[float] = None
            closed = False
            for c, v in data:
                if c == 70:
                    closed = bool(int(v) & 1)
                elif c == 10:
                    cur_x = float(v)
                elif c == 20 and cur_x is not None:
                    pts.append((cur_x, float(v)))
                    cur_x = None
            summary.polyline_count += 1
            summary.total_length_m += _polyline_length(pts, closed) * scale
            if closed and len(pts) >= 3:
                summary.closed_polyline_count += 1
                summary.total_area_m2 += _polygon_area(pts) * (scale ** 2)

        elif etype == "CIRCLE":
            vals = {c: v for c, v in data}
            r = float(vals.get(40, 0.0)) * scale
            summary.circle_count += 1
            summary.total_length_m += 2.0 * math.pi * r
            summary.total_area_m2 += math.pi * (r ** 2)

        elif etype == "ARC":
            vals = {c: v for c, v in data}
            r = float(vals.get(40, 0.0)) * scale
            a1 = float(vals.get(50, 0.0))
            a2 = float(vals.get(51, 360.0))
            sweep = (a2 - a1) % 360.0 or 360.0
            summary.line_count += 1
            summary.total_length_m += r * math.radians(sweep)

        elif etype == "INSERT":
            vals = {c: v for c, v in data}
            bname = vals.get(2, "BLOCK")
            summary.insert_count += 1
            summary.block_counts[bname] = summary.block_counts.get(bname, 0) + 1

    return CADImportResult(
        filepath=str(dxf_path),
        unit_scale_to_m=scale,
        detected_unit_label=_scale_to_label(scale),
        layers=dict(sorted(layers.items())),
        warnings=warnings,
        parser_used="ascii_fallback",
    )


def import_cad_file(
    filepath: Union[str, Path], unit_scale_override: Optional[float] = None
) -> CADImportResult:
    """Import a .DXF (or .DWG via ODA File Converter) file and summarize all layers."""
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"ไม่พบไฟล์: {path}")

    suffix = path.suffix.lower()
    if suffix == ".dwg":
        with tempfile.TemporaryDirectory() as tmpdir:
            converted = _convert_dwg_to_dxf(path, Path(tmpdir))
            res = import_cad_file(converted, unit_scale_override=unit_scale_override)
            res.filepath = str(path)
            return res

    if suffix != ".dxf":
        raise ValueError(f"ไม่รองรับนามสกุลไฟล์ {suffix} (รองรับเฉพาะ .DXF และ .DWG)")

    try:
        import ezdxf  # noqa: F401
        return _parse_with_ezdxf(path, unit_scale_override)
    except ImportError:
        return _parse_dxf_ascii_fallback(path, unit_scale_override)


def create_sample_dxf(filepath: Union[str, Path]) -> Path:
    """Generate a sample structural plan ASCII DXF file (in meters) for testing/demo."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 8m x 10m grid with S-BEAM lines, S-SLAB closed polylines, S-COL blocks, S-ROOF rafters
    dxf_lines = [
        "0", "SECTION", "2", "HEADER",
        "9", "$INSUNITS", "70", "6",  # 6 = Meters
        "0", "ENDSEC",
        "0", "SECTION", "2", "ENTITIES",
    ]

    def _add_line(layer: str, x1: float, y1: float, x2: float, y2: float) -> None:
        dxf_lines.extend([
            "0", "LINE", "8", layer,
            "10", f"{x1:.3f}", "20", f"{y1:.3f}",
            "11", f"{x2:.3f}", "21", f"{y2:.3f}",
        ])

    def _add_rect(layer: str, x: float, y: float, w: float, h: float) -> None:
        dxf_lines.extend([
            "0", "LWPOLYLINE", "8", layer, "90", "4", "70", "1",
            "10", f"{x:.3f}", "20", f"{y:.3f}",
            "10", f"{x + w:.3f}", "20", f"{y:.3f}",
            "10", f"{x + w:.3f}", "20", f"{y + h:.3f}",
            "10", f"{x:.3f}", "20", f"{y + h:.3f}",
        ])

    def _add_insert(layer: str, name: str, x: float, y: float) -> None:
        dxf_lines.extend([
            "0", "INSERT", "8", layer, "2", name,
            "10", f"{x:.3f}", "20", f"{y:.3f}",
        ])

    # Beams along X (3 lines of 8m = 24m) and along Y (3 lines of 10m = 30m) => Total 54m
    for y in (0.0, 5.0, 10.0):
        _add_line("S-BEAM", 0.0, y, 8.0, y)
    for x in (0.0, 4.0, 8.0):
        _add_line("S-BEAM", x, 0.0, x, 10.0)

    # 9 Columns as block inserts
    for x in (0.0, 4.0, 8.0):
        for y in (0.0, 5.0, 10.0):
            _add_insert("S-COL", "COL_C1", x, y)

    # 4 Slab bays (each 4m x 5m = 20 m² => total 80 m²)
    for x in (0.0, 4.0):
        for y in (0.0, 5.0):
            _add_rect("S-SLAB", x, y, 4.0, 5.0)

    # 6 Roof rafters of 5.5m => total 33m
    for i in range(6):
        _add_line("S-ROOF", i * 2.0, 0.0, i * 2.0, 5.5)

    dxf_lines.extend(["0", "ENDSEC", "0", "EOF"])
    path.write_text("\n".join(dxf_lines) + "\n", encoding="utf-8")
    return path


def auto_map_cad_layers_to_project(
    cad_result: CADImportResult,
    project,
    enabled_categories: Optional[List[str]] = None,
) -> List[str]:
    """Automatically map recognized structural CAD layers into Project element lists.

    Recognizes common English and Thai layer naming conventions:
    - Footings: FOOT, FTG, PILE, ฐานราก
    - Columns: COL, เส
    - Beams: BEAM, BM, GB, RB, คาน
    - Slabs: SLAB, FLR, FLOOR, พื้น
    - Roof Steel / Sheets: ROOF, TRUSS, PURLIN, หลังคา, แป, จันทัน
    """
    from ..core.models import (
        BeamItem,
        ColumnItem,
        FootingItem,
        SlabItem,
        SteelRoofItem,
    )

    cats = set(enabled_categories or ["footing", "column", "beam", "slab_stair", "steel_roof"])
    imported_logs: List[str] = []

    for layer_name, lay in cad_result.layers.items():
        up = layer_name.upper()
        est_count = lay.insert_count or lay.closed_polyline_count or lay.circle_count

        if "footing" in cats and any(k in up for k in ("FOOT", "FTG", "PILE", "ฐานราก")):
            cnt = max(1, est_count or lay.entity_count)
            project.footings.append(
                FootingItem(
                    code=f"CAD-{layer_name}",
                    description=f"ฐานรากจากแบบ CAD ({layer_name})",
                    count=cnt,
                )
            )
            imported_logs.append(f"ฐานราก {layer_name}: {cnt} ฐาน")

        elif "column" in cats and any(k in up for k in ("COL", "เสา")):
            cnt = max(1, est_count or lay.entity_count)
            project.columns.append(
                ColumnItem(
                    code=f"CAD-{layer_name}",
                    description=f"เสาจากแบบ CAD ({layer_name})",
                    count=cnt,
                )
            )
            imported_logs.append(f"เสา {layer_name}: {cnt} ต้น")

        elif "beam" in cats and any(k in up for k in ("BEAM", "BM", "GB", "RB", "คาน")):
            if lay.total_length_m > 0:
                project.beams.append(
                    BeamItem(
                        code=f"CAD-{layer_name}",
                        description=f"คานจากแบบ CAD ({layer_name})",
                        count=1,
                        length_m=round(lay.total_length_m, 2),
                    )
                )
                imported_logs.append(f"คาน {layer_name}: ยาว {lay.total_length_m:.2f} ม.")

        elif "slab_stair" in cats and any(k in up for k in ("SLAB", "FLR", "FLOOR", "พื้น")):
            if lay.total_area_m2 > 0:
                project.slabs.append(
                    SlabItem(
                        code=f"CAD-{layer_name}",
                        description=f"พื้นจากแบบ CAD ({layer_name})",
                        slab_type="precast_plank",
                        area_override_m2=round(lay.total_area_m2, 2),
                    )
                )
                imported_logs.append(f"พื้น {layer_name}: พื้นที่ {lay.total_area_m2:.2f} ตร.ม.")

        elif "steel_roof" in cats and any(
            k in up for k in ("ROOF", "TRUSS", "PURLIN", "หลังคา", "แป", "จันทัน")
        ):
            if lay.total_length_m > 0:
                project.steel_roofs.append(
                    SteelRoofItem(
                        code=f"CAD-{layer_name}",
                        member_type="จันทัน/โครงถัก",
                        description=f"โครงหลังคาเหล็กจากแบบ CAD ({layer_name})",
                        count=1,
                        length_m=round(lay.total_length_m, 2),
                    )
                )
                imported_logs.append(f"โครงหลังคา {layer_name}: ยาว {lay.total_length_m:.2f} ม.")
            elif lay.total_area_m2 > 0:
                project.steel_roofs.append(
                    SteelRoofItem(
                        code=f"CAD-{layer_name}",
                        member_type="วัสดุมุงหลังคา",
                        description=f"วัสดุมุงหลังคาจากแบบ CAD ({layer_name})",
                        profile_name="",
                        count=1,
                        length_m=0.0,
                        area_m2=round(lay.total_area_m2, 2),
                        paint_coats=0,
                    )
                )
                imported_logs.append(f"วัสดุมุงหลังคา {layer_name}: {lay.total_area_m2:.2f} ตร.ม.")

    return imported_logs

