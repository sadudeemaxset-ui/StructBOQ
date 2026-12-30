"""PDF (PyMuPDF) and raster image loader with multi-page structural sheet auto-classifier."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import List, Tuple, Union


@dataclass
class PlanPage:
    """Rendered raster bytes of a plan page (PNG bytes) ready for Qt QPixmap."""

    page_index: int
    width_px: int
    height_px: int
    png_bytes: bytes


@dataclass
class PdfPageScan:
    """Auto-classification metadata for a single page inside a multi-page PDF."""

    page_num: int  # 1-indexed
    detected_role: str  # "plan" | "section" | "detail" | "unknown"
    confidence: str  # "high" | "medium" | "low"
    title_snippet: str = ""
    matched_keywords: List[str] = field(default_factory=list)
    has_text: bool = False


# Weighted Thai + English structural drawing keywords
_DETAIL_KEYWORDS = [
    ("แบบขยาย", 5),
    ("ขยายฐานราก", 6),
    ("ขยายเสา", 6),
    ("ขยายคาน", 6),
    ("ขยายบันได", 6),
    ("ตารางคาน", 6),
    ("ตารางเสา", 6),
    ("ตารางฐานราก", 6),
    ("ตารางเหล็ก", 5),
    ("รายการเหล็ก", 5),
    ("รายละเอียดการเสริมเหล็ก", 6),
    ("detail", 5),
    ("typical", 4),
    ("beam schedule", 6),
    ("column schedule", 6),
    ("footing schedule", 6),
    ("rebar", 4),
    ("schedule", 4),
    ("stirrup", 3),
    ("เหล็กปลอก", 3),
    ("db16", 2),
    ("db12", 2),
    ("rb6", 2),
    ("rb9", 2),
]

_SECTION_KEYWORDS = [
    ("รูปตัด", 6),
    ("รูปด้าน", 5),
    ("ตัดโครงสร้าง", 6),
    ("ตัดผ่าน", 5),
    ("section", 5),
    ("cross section", 6),
    ("elevation", 5),
    ("sec.", 4),
    ("ระดับชั้น", 3),
    ("ระดับดิน", 3),
    ("ความสูงชั้น", 4),
]

_PLAN_KEYWORDS = [
    ("แบบแปลน", 6),
    ("แปลนโครงสร้าง", 6),
    ("แปลนฐานราก", 6),
    ("แปลนคาน", 6),
    ("แปลนพื้น", 6),
    ("แปลนหลังคา", 6),
    ("ผังฐานราก", 6),
    ("ผังเสา", 6),
    ("ผังคาน", 6),
    ("แปลน", 4),
    ("foundation plan", 6),
    ("framing plan", 6),
    ("floor plan", 6),
    ("roof plan", 6),
    ("beam plan", 6),
    ("structural plan", 6),
    ("layout", 4),
    ("plan", 3),
]

_SHEET_CODE_RE = re.compile(r"\b(?:ST|S|A|STR)[-\s]?\d{1,3}[A-Z]?\b", re.IGNORECASE)


def _extract_title_snippet(text: str) -> str:
    """Pull out sheet code and/or the most descriptive drawing title line from PDF text."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").splitlines()]
    lines = [ln for ln in lines if len(ln) >= 2]
    if not lines:
        return ""

    sheet_code = ""
    for ln in lines:
        m = _SHEET_CODE_RE.search(ln)
        if m:
            sheet_code = m.group(0).upper().replace(" ", "")
            break

    # Prefer a line containing structural sheet keywords
    priority_terms = (
        "แปลน", "ผัง", "รูปตัด", "รูปด้าน", "แบบขยาย", "ขยาย", "ตาราง",
        "plan", "section", "elevation", "detail", "schedule",
    )
    best_line = ""
    for ln in lines:
        low = ln.lower()
        if any(t in low for t in priority_terms) and len(ln) <= 90:
            best_line = ln
            break
    if not best_line:
        best_line = next((ln for ln in lines if 4 <= len(ln) <= 80), lines[0])

    if sheet_code and sheet_code.lower() not in best_line.lower():
        return f"{sheet_code} — {best_line[:65]}"
    return best_line[:75]


def classify_page_text(text: str, page_num: int = 1) -> PdfPageScan:
    """Classify a PDF page's extracted text into plan / section / detail / unknown."""
    raw = (text or "").strip()
    if len(raw) < 4:
        return PdfPageScan(
            page_num=page_num,
            detected_role="unknown",
            confidence="low",
            title_snippet="(ไม่พบข้อความ — อาจเป็นหน้าภาพสแกน กรุณาดูตัวอย่างแล้วเลือกประเภท)",
            matched_keywords=[],
            has_text=False,
        )

    low = raw.lower()
    scores = {"plan": 0, "section": 0, "detail": 0}
    matched = {"plan": [], "section": [], "detail": []}

    for kw, weight in _DETAIL_KEYWORDS:
        if kw in low:
            scores["detail"] += weight
            matched["detail"].append(kw)
    for kw, weight in _SECTION_KEYWORDS:
        if kw in low:
            scores["section"] += weight
            matched["section"].append(kw)
    for kw, weight in _PLAN_KEYWORDS:
        if kw in low:
            scores["plan"] += weight
            matched["plan"].append(kw)

    best_role = max(scores, key=lambda k: scores[k])
    best_score = scores[best_role]

    if best_score == 0:
        return PdfPageScan(
            page_num=page_num,
            detected_role="unknown",
            confidence="low",
            title_snippet=_extract_title_snippet(raw),
            matched_keywords=[],
            has_text=True,
        )

    sorted_scores = sorted(scores.values(), reverse=True)
    margin = sorted_scores[0] - sorted_scores[1]
    confidence = "high" if (best_score >= 6 and margin >= 3) else ("medium" if best_score >= 4 else "low")
    return PdfPageScan(
        page_num=page_num,
        detected_role=best_role,
        confidence=confidence,
        title_snippet=_extract_title_snippet(raw),
        matched_keywords=matched[best_role][:4],
        has_text=True,
    )


def format_page_ranges(pages: List[int]) -> str:
    """Format sorted 1-based page numbers into compact ranges, e.g. [1,2,3,5,6] -> '1-3, 5-6'."""
    uniq = sorted({int(p) for p in pages if int(p) >= 1})
    if not uniq:
        return ""
    ranges: List[str] = []
    start = prev = uniq[0]
    for p in uniq[1:]:
        if p == prev + 1:
            prev = p
        else:
            ranges.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = p
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


def parse_page_ranges(range_str: str, max_page: int = 9999) -> List[int]:
    """Parse range strings like '1-3, 5, 7-8' into sorted unique 1-based page numbers."""
    pages: set[int] = set()
    for tok in re.split(r"[,;\s]+", (range_str or "").strip()):
        if not tok:
            continue
        if "-" in tok:
            parts = tok.split("-", 1)
            if parts[0].isdigit() and parts[1].isdigit():
                a, b = int(parts[0]), int(parts[1])
                if a > b:
                    a, b = b, a
                for p in range(max(1, a), min(max_page, b) + 1):
                    pages.add(p)
        elif tok.isdigit():
            p = int(tok)
            if 1 <= p <= max_page:
                pages.add(p)
    return sorted(pages)


class PlanDocument:
    """Unified wrapper over multi-page PDF documents and single-page raster images."""

    SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}

    def __init__(self, filepath: Union[str, Path]) -> None:
        self.path = Path(filepath)
        if not self.path.exists():
            raise FileNotFoundError(f"ไม่พบไฟล์แบบแปลน: {self.path}")
        self.ext = self.path.suffix.lower()
        self._pdf_doc = None
        self.page_count = 1

        if self.ext == ".pdf":
            try:
                import fitz  # type: ignore  # PyMuPDF
            except ImportError as exc:
                raise RuntimeError(
                    "ต้องการไลบรารี PyMuPDF เพื่อเปิดไฟล์ PDF — ติดตั้งด้วยคำสั่ง: pip install PyMuPDF"
                ) from exc
            self._pdf_doc = fitz.open(str(self.path))
            self.page_count = len(self._pdf_doc)
        elif self.ext not in self.SUPPORTED_IMAGE_EXTS:
            raise ValueError(
                f"ไม่รองรับไฟล์แบบแปลนชนิด {self.ext} (รองรับ PDF, PNG, JPG, BMP, TIFF, WEBP)"
            )

    def extract_page_text(self, page_index: int = 0) -> str:
        """Extract selectable text from a PDF page (empty string for images or scanned PDFs)."""
        if self._pdf_doc is None:
            return ""
        idx = max(0, min(page_index, self.page_count - 1))
        try:
            return self._pdf_doc.load_page(idx).get_text("text") or ""
        except Exception:
            return ""

    def scan_all_pages(self) -> List[PdfPageScan]:
        """Scan every page of a multi-page PDF and auto-detect Plan / Section / Detail roles."""
        results: List[PdfPageScan] = []
        for idx in range(self.page_count):
            text = self.extract_page_text(idx)
            results.append(classify_page_text(text, page_num=idx + 1))
        return results

    def render_page(self, page_index: int = 0, dpi: int = 150) -> PlanPage:
        """Render the selected page as PNG bytes."""
        if self._pdf_doc is not None:
            idx = max(0, min(page_index, self.page_count - 1))
            page = self._pdf_doc.load_page(idx)
            zoom = dpi / 72.0
            import fitz  # type: ignore

            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            return PlanPage(
                page_index=idx,
                width_px=pix.width,
                height_px=pix.height,
                png_bytes=pix.tobytes("png"),
            )

        # Raster image via Pillow (or direct bytes)
        data = self.path.read_bytes()
        w, h = self._probe_image_size()
        return PlanPage(page_index=0, width_px=w, height_px=h, png_bytes=data)

    def _probe_image_size(self) -> Tuple[int, int]:
        try:
            from PIL import Image

            with Image.open(self.path) as img:
                return img.size
        except Exception:
            return (0, 0)

    def close(self) -> None:
        if self._pdf_doc is not None:
            self._pdf_doc.close()
            self._pdf_doc = None

    def __enter__(self) -> "PlanDocument":
        return self

    def __exit__(self, *args) -> None:
        self.close()
