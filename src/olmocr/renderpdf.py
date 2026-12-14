"""PDF to PNG rendering using poppler (pdftoppm).
Extracted from: olmocr/data/renderpdf.py (allenai/olmocr).
Requires poppler-utils (Ubuntu: sudo apt-get install poppler-utils).
"""

import base64
import io
import subprocess
from typing import List

from PIL import Image


def get_pdf_media_box_width_height(local_pdf_path: str, page_num: int) -> tuple:
    """Return the (width, height) MediaBox of a 1-indexed page in PDF points, via pdfinfo."""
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
    """Render a 1-indexed PDF page to a base64 PNG whose longest side is target_longest_image_dim px."""
    longest_dim = max(get_pdf_media_box_width_height(local_pdf_path, page_num))

    # MediaBox is in points (72 per inch)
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
    """Convert image bytes (JPEG/PNG) to a base64 PNG, downscaled so the longest side is at most target_longest_image_dim."""
    img = Image.open(io.BytesIO(image_bytes))
    w, h = img.size
    longest = max(w, h)

    if longest > target_longest_image_dim:
        scale = target_longest_image_dim / longest
        new_w, new_h = int(w * scale), int(h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)

    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")
