"""PDF (PyMuPDF) and raster image loader for the on-screen takeoff canvas."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple, Union


@dataclass
class PlanPage:
    """Rendered raster bytes of a plan page (PNG bytes) ready for Qt QPixmap."""

    page_index: int
    width_px: int
    height_px: int
    png_bytes: bytes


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
