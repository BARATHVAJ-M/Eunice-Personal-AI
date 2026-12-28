"""Pure, single-purpose OS filesystem operations."""
import shutil
from typing import Any, Dict

from .path_guard import validate_safe_path
from .schemas import (
    DeleteFileInput,
    DeleteFileOutput,
    FileEntry,
    ListFilesInput,
    ListFilesOutput,
    OcrImageInput,
    ReadFileInput,
    ReadFileOutput,
    WriteFileInput,
    WriteFileOutput,
)

# File size safety limit for text reads (10 MB)
_MAX_READABLE_FILE_BYTES = 10 * 1024 * 1024


def list_directory(params: ListFilesInput) -> Dict[str, Any]:
    """Lists files and subdirectories inside a directory."""
    target = validate_safe_path(params.path, write_access=False)
    if not target.exists():
        raise FileNotFoundError(f"Directory does not exist: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {target}")

    entries = []
    for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if not params.include_hidden and item.name.startswith("."):
            continue
        size = 0 if item.is_dir() else item.stat().st_size
        entries.append(FileEntry(name=item.name, is_dir=item.is_dir(), size_bytes=size))

    return ListFilesOutput(
        path=str(target),
        entries=entries,
        total_count=len(entries),
    ).model_dump()


def read_text_file(params: ReadFileInput) -> Dict[str, Any]:
    """Reads text content from a file with binary and size protection."""
    target = validate_safe_path(params.path, write_access=False)
    if not target.exists():
        raise FileNotFoundError(f"File does not exist: {target}")
    if not target.is_file():
        raise IsADirectoryError(f"Path is a directory, not a file: {target}")

    size = target.stat().st_size
    if size > _MAX_READABLE_FILE_BYTES:
        raise ValueError(f"File exceeds {_MAX_READABLE_FILE_BYTES // (1024 * 1024)}MB safe read limit ({size} bytes).")

    # Quick binary check on first 1024 bytes
    with open(target, "rb") as bf:
        sample = bf.read(1024)
        if b"\x00" in sample:
            raise ValueError(f"Cannot read binary file as text: {target}")

    with open(target, "r", encoding="utf-8", errors="replace") as tf:
        content = tf.read(params.max_chars + 1)

    truncated = len(content) > params.max_chars
    if truncated:
        content = content[: params.max_chars]

    return ReadFileOutput(
        path=str(target),
        content=content,
        size_bytes=size,
        truncated=truncated,
    ).model_dump()


def ocr_image_file(params: OcrImageInput) -> Dict[str, Any]:
    """Extracts text from a local image file cleanly using offline RapidOCR."""
    from eunice.core.documents.ocr import extract_text_from_image_file

    target = validate_safe_path(params.path, write_access=False)
    if not target.exists():
        raise FileNotFoundError(f"Image file does not exist: {target}")
    if not target.is_file():
        raise IsADirectoryError(f"Path is a directory, not an image file: {target}")

    text = extract_text_from_image_file(target)
    return {
        "path": str(target),
        "text": text,
        "chars": len(text),
    }


def write_text_file(params: WriteFileInput) -> Dict[str, Any]:
    """Writes text content to a file safely."""
    target = validate_safe_path(params.path, write_access=True)
    if target.exists() and not params.overwrite:
        raise FileExistsError(f"File already exists and overwrite=False: {target}")
    if target.exists() and target.is_dir():
        raise IsADirectoryError(f"Cannot overwrite a directory with a file: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(params.content)

    return WriteFileOutput(
        path=str(target),
        bytes_written=len(params.content.encode("utf-8")),
    ).model_dump()


def delete_target(params: DeleteFileInput) -> Dict[str, Any]:
    """Deletes a file or directory (requires recursive=True for non-empty directories)."""
    target = validate_safe_path(params.path, write_access=True)
    if not target.exists():
        raise FileNotFoundError(f"Target does not exist: {target}")

    if target.is_file() or target.is_symlink():
        target.unlink()
        deleted_type = "file"
    elif target.is_dir():
        if params.recursive:
            shutil.rmtree(target)
        else:
            # rmdir only succeeds if empty; prevents accidental wipe of populated folders
            target.rmdir()
        deleted_type = "directory"
    else:
        raise ValueError(f"Unsupported filesystem target: {target}")

    return DeleteFileOutput(
        path=str(target),
        deleted_type=deleted_type,
    ).model_dump()
