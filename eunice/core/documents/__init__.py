"""Document extraction, page-aware chunking, and permission-gated Study Vault RAG service."""
from .extractor import (
    ALLOWED_STUDY_EXTENSIONS,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    DEFAULT_MAX_PAGES_PER_FILE,
    DocumentChunk,
    DocumentExtractionResult,
    ExtractedPage,
    chunk_pages,
    compute_file_sha256,
    extract_document,
)
from .service import StudyVaultService, wrap_untrusted_study_context

__all__ = [
    "ALLOWED_STUDY_EXTENSIONS",
    "DEFAULT_MAX_FILE_SIZE_BYTES",
    "DEFAULT_MAX_PAGES_PER_FILE",
    "DocumentChunk",
    "DocumentExtractionResult",
    "ExtractedPage",
    "StudyVaultService",
    "chunk_pages",
    "compute_file_sha256",
    "extract_document",
    "wrap_untrusted_study_context",
]
