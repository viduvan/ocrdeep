"""File-type helpers, DOC/DOCX conversion and page/crop rendering for OCR."""
import io
import logging
import os
import shutil
import subprocess
from typing import Optional

import fitz  # PyMuPDF
import pillow_heif
from PIL import Image

from src import config

logger = logging.getLogger(__name__)

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = None  # scanned documents can be very large

SUPPORTED_EXTENSIONS = (".png", ".jpg", ".jpeg", ".pdf", ".doc", ".docx")
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")
INVOICE_HEADER_RATIO = 0.35
BOL_HEADER_RATIO = 0.45  # B/L headers are taller than invoice headers
MAX_RENDER_DIM = 4096


def is_pdf(path: str) -> bool:
    return path.lower().endswith(".pdf")


def is_word(path: str) -> bool:
    return path.lower().endswith((".doc", ".docx"))


def convert_docx_to_pdf(docx_path: str) -> str:
    """Convert DOC/DOCX to PDF with headless LibreOffice; return the PDF path."""
    output_dir = os.path.dirname(docx_path) or "."
    profile_dir = os.path.join(output_dir, f"lo_profile_{os.getpid()}")
    try:
        result = subprocess.run(
            [
                "libreoffice", "--headless", "--norestore", "--nolockcheck",
                f"-env:UserInstallation=file://{profile_dir}",
                "--convert-to", "pdf", "--outdir", output_dir, docx_path,
            ],
            check=True, timeout=120, capture_output=True, text=True,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"LibreOffice conversion timed out for {docx_path}")
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"LibreOffice conversion failed: {e.stderr}")
    except FileNotFoundError:
        raise RuntimeError("LibreOffice not found. Install with: apt-get install libreoffice-writer")
    finally:
        if os.path.isdir(profile_dir):
            shutil.rmtree(profile_dir, ignore_errors=True)

    pdf_path = os.path.splitext(docx_path)[0] + ".pdf"
    if not os.path.exists(pdf_path):
        raise RuntimeError(f"PDF was not created at {pdf_path}. LibreOffice output: {result.stdout}")
    logger.info(f"Converted {os.path.basename(docx_path)} -> {os.path.basename(pdf_path)}")
    return pdf_path


def _to_png(img: Image.Image) -> bytes:
    if img.mode != "RGB":
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def get_image_bytes(path: str) -> bytes:
    """Return the image as RGB PNG bytes (raw file bytes if Pillow cannot read it)."""
    try:
        with Image.open(path) as img:
            return _to_png(img)
    except Exception as e:
        logger.warning(f"PIL failed to load {path}: {e}")
        with open(path, "rb") as f:
            return f.read()


def get_pdf_page_count(path: str) -> int:
    try:
        with fitz.open(path) as doc:
            return len(doc)
    except Exception as e:
        logger.warning(f"Failed to get PDF page count for {path}: {e}")
        return 0


def extract_pdf_page_bytes(path: str, page_index: int, target_dpi: int = 300) -> bytes:
    """Render one PDF page to PNG, directly at the size the VLM will use."""
    with fitz.open(path) as doc:
        page = doc.load_page(page_index)
        longest = max(page.rect.width, page.rect.height)
        zoom = target_dpi / 72.0
        if longest * zoom > MAX_RENDER_DIM:
            zoom = MAX_RENDER_DIM / longest
        if config.TARGET_LONGEST_IMAGE_DIM and longest * zoom > config.TARGET_LONGEST_IMAGE_DIM:
            zoom = config.TARGET_LONGEST_IMAGE_DIM / longest
        zoom = max(zoom, 0.5)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return _to_png(img)


def _crop_image_top(path: str, ratio: float) -> Optional[bytes]:
    with Image.open(path) as img:
        w, h = img.size
        cropped = img.crop((0, 0, w, int(h * ratio)))
        buf = io.BytesIO()
        cropped.save(buf, format="PNG")
        return buf.getvalue()


def crop_page_top(path: str, page_index: int, ratio: float = INVOICE_HEADER_RATIO) -> Optional[bytes]:
    """PNG bytes of the top `ratio` of a page (header zoom pass); None on failure."""
    try:
        if not is_pdf(path):
            return _crop_image_top(path, ratio)
        with fitz.open(path) as doc:
            if page_index >= len(doc):
                logger.warning(f"Page index {page_index} out of range for PDF with {len(doc)} pages")
                return None
            page = doc.load_page(page_index)
            r = page.rect
            clip = fitz.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * ratio)
            return page.get_pixmap(matrix=fitz.Matrix(1, 1), clip=clip, alpha=False).tobytes("png")
    except Exception as e:
        logger.warning(f"Header crop failed for page {page_index}: {e}")
        return None
