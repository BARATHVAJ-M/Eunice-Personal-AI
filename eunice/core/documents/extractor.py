"""Pure local document extractor and page-aware text chunker for Study Vaults."""
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
from typing import FrozenSet, List, Optional

from .ocr import extract_text_from_image_bytes, is_ocr_available

ALLOWED_STUDY_EXTENSIONS: FrozenSet[str] = frozenset({".pdf", ".txt", ".md"})
DEFAULT_MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
DEFAULT_MAX_PAGES_PER_FILE = 250
_MAX_OCR_PAGES_PER_PDF = 30
_MAX_OCR_IMAGES_PER_PAGE = 5
_MIN_SCANNED_PDF_CHARS = 30
_WHITESPACE_RE = re.compile(r"[ \t]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class ExtractedPage:
    """Single extracted document page (1-based page_num)."""
    page_num: int
    text: str


@dataclass(frozen=True)
class DocumentChunk:
    """Page-attributed text chunk ready for embedding."""
    chunk_index: int
    page_num: int
    text: str


@dataclass
class DocumentExtractionResult:
    """Outcome of extracting text from one approved study file."""
    file_path: str
    relative_path: str
    file_sha256: str
    size_bytes: int
    page_count: int
    pages: List[ExtractedPage] = field(default_factory=list)
    status: str = "indexed"
    warning: Optional[str] = None


def _clean_text(raw: str) -> str:
    lines = [_WHITESPACE_RE.sub(" ", line).strip() for line in (raw or "").replace("\r\n", "\n").split("\n")]
    joined = "\n".join(lines).strip()
    return _NEWLINES_RE.sub("\n\n", joined)


def compute_file_sha256(path: Path) -> str:
    """Computes SHA-256 hex digest using bounded chunked streaming reads."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(65536)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def extract_document(
    path: Path,
    relative_path: str,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
    max_pages: int = DEFAULT_MAX_PAGES_PER_FILE,
) -> DocumentExtractionResult:
    """Extracts page-tagged text from .pdf, .txt, or .md safely without crashing on bad files."""
    ext = path.suffix.lower()
    size_bytes = path.stat().st_size
    if ext not in ALLOWED_STUDY_EXTENSIONS:
        return DocumentExtractionResult(
            file_path=str(path),
            relative_path=relative_path,
            file_sha256="",
            size_bytes=size_bytes,
            page_count=0,
            status="unsupported",
            warning=f"Unsupported file extension '{ext}'.",
        )

    if size_bytes > max_file_size_bytes:
        limit_mb = round(max_file_size_bytes / (1024 * 1024), 1)
        return DocumentExtractionResult(
            file_path=str(path),
            relative_path=relative_path,
            file_sha256="",
            size_bytes=size_bytes,
            page_count=0,
            status="skipped_too_large",
            warning=f"File exceeds {limit_mb} MB limit ({size_bytes} bytes).",
        )

    file_hash = compute_file_sha256(path)

    if ext in (".txt", ".md"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as tf:
                cleaned = _clean_text(tf.read())
        except Exception as exc:
            return DocumentExtractionResult(
                file_path=str(path),
                relative_path=relative_path,
                file_sha256=file_hash,
                size_bytes=size_bytes,
                page_count=0,
                status="error",
                warning=f"Failed reading text file: {exc}",
            )
        if not cleaned:
            return DocumentExtractionResult(
                file_path=str(path),
                relative_path=relative_path,
                file_sha256=file_hash,
                size_bytes=size_bytes,
                page_count=1,
                pages=[],
                status="empty",
                warning="Document contains no readable text.",
            )
        return DocumentExtractionResult(
            file_path=str(path),
            relative_path=relative_path,
            file_sha256=file_hash,
            size_bytes=size_bytes,
            page_count=1,
            pages=[ExtractedPage(page_num=1, text=cleaned)],
            status="indexed",
        )

    # .pdf extraction via pypdf
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                if reader.decrypt("") == 0:
                    return DocumentExtractionResult(
                        file_path=str(path),
                        relative_path=relative_path,
                        file_sha256=file_hash,
                        size_bytes=size_bytes,
                        page_count=len(reader.pages),
                        status="encrypted",
                        warning="PDF is password-protected/encrypted and cannot be read.",
                    )
            except Exception:
                return DocumentExtractionResult(
                    file_path=str(path),
                    relative_path=relative_path,
                    file_sha256=file_hash,
                    size_bytes=size_bytes,
                    page_count=0,
                    status="encrypted",
                    warning="PDF is password-protected/encrypted and cannot be read.",
                )

        total_pages = len(reader.pages)
        pages_to_read = min(total_pages, max(1, max_pages))
        extracted_pages: List[ExtractedPage] = []
        total_chars = 0
        ocr_pages_used = 0
        ocr_ready = is_ocr_available()

        for idx in range(pages_to_read):
            page_obj = reader.pages[idx]
            raw_page = page_obj.extract_text() or ""
            cleaned_page = _clean_text(raw_page)
            if len(cleaned_page) < _MIN_SCANNED_PDF_CHARS and ocr_ready and ocr_pages_used < _MAX_OCR_PAGES_PER_PDF:
                page_images = getattr(page_obj, "images", None) or []
                if page_images:
                    ocr_parts: List[str] = []
                    for img_obj in list(page_images)[:_MAX_OCR_IMAGES_PER_PAGE]:
                        raw_img_bytes = getattr(img_obj, "data", None)
                        if isinstance(raw_img_bytes, (bytes, bytearray)) and raw_img_bytes:
                            part_text = _clean_text(extract_text_from_image_bytes(bytes(raw_img_bytes)))
                            if part_text:
                                ocr_parts.append(part_text)
                    if ocr_parts:
                        merged = _clean_text("\n".join(([cleaned_page] if cleaned_page else []) + ocr_parts))
                        if len(merged) > len(cleaned_page):
                            cleaned_page = merged
                            ocr_pages_used += 1
            if cleaned_page:
                extracted_pages.append(ExtractedPage(page_num=idx + 1, text=cleaned_page))
                total_chars += len(cleaned_page)

        warning: Optional[str] = None
        if total_pages > pages_to_read:
            warning = f"Truncated extraction at {pages_to_read} of {total_pages} pages."
        elif ocr_pages_used > 0:
            warning = f"Applied offline OCR to {ocr_pages_used} scanned PDF page(s)."

        if total_pages > 0 and total_chars < _MIN_SCANNED_PDF_CHARS and not (ocr_pages_used > 0 and total_chars > 0):
            return DocumentExtractionResult(
                file_path=str(path),
                relative_path=relative_path,
                file_sha256=file_hash,
                size_bytes=size_bytes,
                page_count=total_pages,
                pages=[],
                status="scanned_warning",
                warning="Appears to be a scanned/image-only PDF (no selectable text extracted).",
            )

        if not extracted_pages:
            return DocumentExtractionResult(
                file_path=str(path),
                relative_path=relative_path,
                file_sha256=file_hash,
                size_bytes=size_bytes,
                page_count=total_pages,
                pages=[],
                status="empty",
                warning="PDF contains no extractable text.",
            )

        return DocumentExtractionResult(
            file_path=str(path),
            relative_path=relative_path,
            file_sha256=file_hash,
            size_bytes=size_bytes,
            page_count=total_pages,
            pages=extracted_pages,
            status="indexed",
            warning=warning,
        )
    except Exception as exc:
        return DocumentExtractionResult(
            file_path=str(path),
            relative_path=relative_path,
            file_sha256=file_hash,
            size_bytes=size_bytes,
            page_count=0,
            status="error",
            warning=f"PDF parse error: {exc}",
        )


def chunk_pages(
    pages: List[ExtractedPage],
    chunk_chars: int = 700,
    overlap_chars: int = 100,
) -> List[DocumentChunk]:
    """Splits extracted pages into overlapping chunks while preserving exact 1-based page numbers."""
    size = max(120, int(chunk_chars))
    overlap = max(0, min(int(overlap_chars), size // 2))
    chunks: List[DocumentChunk] = []
    chunk_idx = 0

    for page in pages:
        text = page.text.strip()
        if not text:
            continue
        start = 0
        length = len(text)
        while start < length:
            end = min(length, start + size)
            if end < length:
                # Prefer cutting near whitespace so words stay intact
                split_at = text.rfind(" ", start + size // 2, end)
                if split_at > start:
                    end = split_at
            piece = text[start:end].strip()
            if piece:
                chunks.append(DocumentChunk(chunk_index=chunk_idx, page_num=page.page_num, text=piece))
                chunk_idx += 1
            if end >= length:
                break
            next_start = max(start + 1, end - overlap)
            start = next_start

    return chunks
