"""Filesystem Media Blob Store for Chat Images (keeps SQLite lean)."""
import base64
from pathlib import Path
import re
import shutil
from typing import List
import uuid

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_DATA_URI_PREFIX_RE = re.compile(r"^data:image/[A-Za-z0-9+.-]+;base64,", re.IGNORECASE)
_MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB safety ceiling per uploaded image


class LocalMediaStore:
    """Stores and serves uploaded chat images cleanly under storage/media/<conversation_id>/."""

    def __init__(self, root_dir: str | Path):
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _validate_segment(value: str, label: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned or cleaned in (".", "..") or not _SAFE_SEGMENT_RE.match(cleaned):
            raise ValueError(f"Invalid media {label}: {value!r}")
        return cleaned

    def save_base64_images(self, conversation_id: str, images_b64: List[str]) -> List[str]:
        """Writes decoded images to disk and returns relative API URLs (/api/media/...)."""
        if not images_b64:
            return []
        safe_conv = self._validate_segment(conversation_id, "conversation_id")
        conv_dir = (self._root / safe_conv).resolve()
        if not conv_dir.is_relative_to(self._root):
            raise ValueError("Resolved media directory escaped media root.")
        conv_dir.mkdir(parents=True, exist_ok=True)

        urls: List[str] = []
        for raw in images_b64[:4]:
            cleaned = _DATA_URI_PREFIX_RE.sub("", str(raw or "").strip())
            if not cleaned:
                continue
            try:
                raw_bytes = base64.b64decode(cleaned, validate=True)
            except Exception as exc:
                raise ValueError(f"Invalid base64 image payload: {exc}") from exc
            if len(raw_bytes) > _MAX_IMAGE_BYTES:
                raise ValueError("Image exceeds 8 MB maximum size limit.")

            ext = ".png" if raw_bytes.startswith(b"\x89PNG") else ".jpg"
            fname = f"{uuid.uuid4().hex[:12]}{ext}"
            dest = (conv_dir / fname).resolve()
            if not dest.is_relative_to(conv_dir):
                raise ValueError("Media file path escaped conversation folder.")
            dest.write_bytes(raw_bytes)
            urls.append(f"/api/media/{safe_conv}/{fname}")
        return urls

    def resolve_media_path(self, conversation_id: str, filename: str) -> Path:
        """Resolves a media path inside storage/media cleanly, rejecting traversal."""
        safe_conv = self._validate_segment(conversation_id, "conversation_id")
        safe_file = self._validate_segment(filename, "filename")
        target = (self._root / safe_conv / safe_file).resolve()
        if not target.is_relative_to(self._root):
            raise ValueError("Media path traversal blocked.")
        if not target.is_file():
            raise FileNotFoundError(f"Media '{safe_conv}/{safe_file}' not found.")
        return target

    def delete_conversation_media(self, conversation_id: str) -> bool:
        """Deletes stored media for a deleted conversation."""
        try:
            safe_conv = self._validate_segment(conversation_id, "conversation_id")
        except ValueError:
            return False
        conv_dir = (self._root / safe_conv).resolve()
        if not conv_dir.is_relative_to(self._root) or not conv_dir.is_dir():
            return False
        shutil.rmtree(conv_dir, ignore_errors=True)
        return True
