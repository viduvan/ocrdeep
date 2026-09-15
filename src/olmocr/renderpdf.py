# src/olmocr/renderpdf.py
"""
PDF to PNG rendering using poppler (pdftoppm).
Extracted from: olmocr/data/renderpdf.py (allenai/olmocr)

Requires system package: poppler-utils
  Ubuntu: sudo apt-get install poppler-utils
"""

import base64
import io
import subprocess
from typing import List

from PIL import Image


def get_pdf_media_box_width_height(local_pdf_path: str, page_num: int) -> tuple:
    """
    Get the MediaBox dimensions for a specific page using pdfinfo.
    
    Args:
        local_pdf_path: Path to the PDF file
        page_num: Page number (1-indexed)
        
    Returns:
        Tuple of (width, height) in PDF points
    """
    command = [
        "pdfinfo", "-f", str(page_num), "-l", str(page_num),
        "-box", "-enc", "UTF-8", local_pdf_path
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    if result.returncode != 0:
        raise ValueError(f"Error running pdfinfo: {result.stderr}")

    for line in result.stdout.splitlines():
        if "MediaBox" in line:
            media_box_str: List[str] = line.split(":")[1].strip().split()
            media_box: List[float] = [float(x) for x in media_box_str]
            return abs(media_box[0] - media_box[2]), abs(media_box[3] - media_box[1])

    raise ValueError("MediaBox not found in the PDF info.")


def render_pdf_to_base64png(
    local_pdf_path: str,
    page_num: int,
    target_longest_image_dim: int = 2048,
) -> str:
    """
    Render a single PDF page to base64-encoded PNG using pdftoppm.
    
    Args:
        local_pdf_path: Path to the PDF file
        page_num: Page number (1-indexed)
        target_longest_image_dim: Target resolution for the longest dimension (px)
        
    Returns:
        Base64-encoded PNG string
    """
    longest_dim = max(get_pdf_media_box_width_height(local_pdf_path, page_num))

    # 72 pixels per point is the conversion factor
    dpi = target_longest_image_dim * 72 / longest_dim

    pdftoppm_result = subprocess.run(
        [
            "pdftoppm",
            "-png",
            "-f", str(page_num),
            "-l", str(page_num),
            "-r", str(int(dpi)),
            local_pdf_path,
        ],
        timeout=120,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if pdftoppm_result.returncode != 0:
        raise RuntimeError(f"pdftoppm failed: {pdftoppm_result.stderr.decode()}")

    return base64.b64encode(pdftoppm_result.stdout).decode("utf-8")


def render_image_to_base64png(
    image_bytes: bytes,
    target_longest_image_dim: int = 2048,
) -> str:
    """
    Convert raw image bytes (JPEG/PNG) to a base64-encoded PNG,
    resized so the longest dimension = target_longest_image_dim.
    
    Used for direct image uploads (not PDF pages).
    """
    img = Image.open(io.BytesIO(image_bytes))
    w, h = img.size
    longest = max(w, h)

    if longest > target_longest_image_dim:
        scale = target_longest_image_dim / longest
        new_w, new_h = int(w * scale), int(h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)

    # Convert to RGB if needed (e.g., RGBA or palette images)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")
