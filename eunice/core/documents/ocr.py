"""100% Offline Lightweight OCR via RapidOCR ONNXRuntime + Pillow."""
from __future__ import annotations

import base64
import io
import threading
from pathlib import Path
from typing import Any, List, Optional, Sequence

from eunice.foundation.utils.logger import logger

_OCR_LOCK = threading.Lock()
_OCR_INSTANCE: Any = None
_OCR_LOAD_FAILED = False
_MAX_OCR_IMAGE_DIM = 1800


def is_ocr_available() -> bool:
    """Returns True if rapidocr_onnxruntime is importable in the active environment."""
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        return False


def _get_ocr_engine() -> Any:
    global _OCR_INSTANCE, _OCR_LOAD_FAILED
    if _OCR_INSTANCE is not None:
        return _OCR_INSTANCE
    if _OCR_LOAD_FAILED:
        return None
    with _OCR_LOCK:
        if _OCR_INSTANCE is not None:
            return _OCR_INSTANCE
        if _OCR_LOAD_FAILED:
            return None
        try:
            from rapidocr_onnxruntime import RapidOCR

            _OCR_INSTANCE = RapidOCR()
            return _OCR_INSTANCE
        except Exception as exc:
            _OCR_LOAD_FAILED = True
            logger.warning(f"Offline RapidOCR unavailable: {exc}")
            return None


def _decode_image_to_rgb_array(image_bytes: bytes) -> Any:
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        w, h = img.size
        longest = max(w, h)
        if longest > _MAX_OCR_IMAGE_DIM:
            scale = _MAX_OCR_IMAGE_DIM / float(longest)
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.BILINEAR)
        return np.asarray(img)


def extract_text_from_image_bytes(image_bytes: bytes) -> str:
    """Extracts text lines from raw PNG/JPEG/WebP bytes using offline RapidOCR (<1s)."""
    if not image_bytes:
        return ""
    engine = _get_ocr_engine()
    if engine is None:
        return ""
    try:
        arr = _decode_image_to_rgb_array(image_bytes)
        result, _elapse = engine(arr)
    except Exception as exc:
        logger.debug(f"OCR skipped on image bytes: {exc}")
        return ""

    if not result:
        return ""
    lines: List[str] = []
    for item in result:
        # RapidOCR returns [box, text, confidence] entries
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            txt = str(item[1] or "").strip()
            if txt:
                lines.append(txt)
    return "\n".join(lines).strip()


def extract_text_from_image_file(path: Path) -> str:
    """Reads a local image file and returns extracted OCR text."""
    return extract_text_from_image_bytes(path.read_bytes())


def extract_text_from_base64_images(images: Sequence[str], max_images: int = 4) -> str:
    """Runs offline OCR across base64 / data-URI image attachments."""
    blocks: List[str] = []
    for idx, raw in enumerate(list(images)[:max(1, max_images)], start=1):
        s = str(raw or "").strip()
        if not s or s.startswith(("/api/", "http://", "https://")):
            continue
        if s.startswith("data:") and "," in s:
            s = s.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(s, validate=False)
        except Exception:
            continue
        text = extract_text_from_image_bytes(raw_bytes)
        if text:
            blocks.append(f"[Image {idx} Text]\n{text}" if len(images) > 1 else text)
    return "\n\n".join(blocks).strip()
