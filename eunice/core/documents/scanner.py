"""Safe Study Vault Path Normalization, ID Builders & File Discovery."""
import hashlib
import os
from pathlib import Path
import re
from typing import List, Tuple

from eunice.foundation.security.path_guard import (
    _SENSITIVE_DIR_NAMES,
    PathSecurityError,
    validate_vault_child,
)
from .extractor import ALLOWED_STUDY_EXTENSIONS


def build_vault_id(root: Path) -> str:
    norm = os.path.normcase(str(root.resolve()))
    return f"vault-{hashlib.sha256(norm.encode('utf-8')).hexdigest()[:12]}"


def build_file_id(vault_id: str, relative_path: str) -> str:
    norm_rel = relative_path.replace("\\", "/").strip().lower()
    return hashlib.sha256(f"{vault_id}:{norm_rel}".encode("utf-8")).hexdigest()[:16]


def normalize_path_key(raw_path: str) -> str:
    cleaned = (raw_path or "").strip().strip(" \t\r\n\"'")
    if not cleaned:
        return ""
    expanded = os.path.expanduser(cleaned)
    try:
        resolved = str(Path(expanded).resolve())
    except Exception:
        resolved = os.path.normpath(expanded)
    return os.path.normcase(resolved)


def scan_eligible_files(
    vault_root: Path,
    max_files: int,
) -> Tuple[List[Tuple[Path, str, int]], List[str]]:
    """Safely discovers readable documents inside vault_root with symlink escape blocking."""
    discovered: List[Tuple[Path, str, int]] = []
    warnings: List[str] = []

    for current_dir, dirnames, filenames in os.walk(vault_root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames
            if not d.startswith(".") and os.path.normcase(d) not in _SENSITIVE_DIR_NAMES
        )
        cur_path = Path(current_dir)
        for fname in sorted(filenames):
            if fname.startswith("."):
                continue
            candidate = cur_path / fname
            if candidate.suffix.lower() not in ALLOWED_STUDY_EXTENSIONS:
                continue
            try:
                safe_file = validate_vault_child(vault_root, candidate)
            except PathSecurityError as exc:
                warnings.append(str(exc))
                continue

            if len(discovered) >= max_files:
                warnings.append(
                    f"Vault file cap reached ({max_files} files); remaining files skipped."
                )
                return discovered, warnings

            rel = safe_file.relative_to(vault_root.resolve()).as_posix()
            size_bytes = safe_file.stat().st_size
            discovered.append((safe_file, rel, size_bytes))

    return discovered, warnings
