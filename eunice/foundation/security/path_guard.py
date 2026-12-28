"""Path resolution and security guardrails for local filesystem access."""
import os
from pathlib import Path
import tempfile
from typing import Optional, Tuple

from eunice.foundation.config import settings


class PathSecurityError(PermissionError):
    """Raised when a requested path targets a protected OS or secret location."""


def _resolve_eunice_root() -> Path:
    """Walk parent directories to locate the eunice/ root (foundation/ + storage/)."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "foundation").is_dir() and (parent / "storage").is_dir():
            return parent
    return here.parents[2]


def _norm_prefix(env_var: str, fallback: str) -> str:
    raw = os.environ.get(env_var) or fallback
    return os.path.normcase(str(Path(raw).resolve()))


# Protected Windows system directories that should never be modified or deleted by AI
_PROTECTED_PREFIXES = (
    os.path.normcase(os.environ.get("WINDIR") or r"C:\Windows"),
    os.path.normcase(os.environ.get("ProgramFiles") or r"C:\Program Files"),
    os.path.normcase(os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"),
)

_SENSITIVE_DIR_NAMES = frozenset({
    ".ssh",
    ".aws",
    ".gnupg",
    ".kube",
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "$recycle.bin",
    "system volume information",
})

_EUNICE_ROOT = _resolve_eunice_root()


def _resolve_under_root(raw_path: Optional[str]) -> Optional[str]:
    """Resolve relative configured secret paths against _EUNICE_ROOT rather than CWD."""
    if not raw_path:
        return None
    cleaned = str(raw_path).strip()
    if not cleaned:
        return None
    candidate = Path(os.path.expanduser(cleaned))
    if not candidate.is_absolute():
        candidate = _EUNICE_ROOT / candidate
    return os.path.normcase(str(candidate.resolve()))


def _build_protected_eunice_paths() -> Tuple[str, ...]:
    candidates = [
        _resolve_under_root(".env"),
        _resolve_under_root("storage/secrets"),
        _resolve_under_root("storage/gmail_credentials.json"),
        _resolve_under_root("storage/gmail_token.json"),
        _resolve_under_root(getattr(settings.paths, "secrets_dir", None)),
        _resolve_under_root(getattr(settings.secrets, "gmail_credentials_path", None)),
        _resolve_under_root(getattr(settings.secrets, "gmail_token_path", None)),
        _resolve_under_root("storage/secrets/canva_token.json"),
        _resolve_under_root(getattr(settings.secrets, "canva_token_path", None)),
    ]
    seen = set()
    unique = []
    for item in candidates:
        if item and item not in seen:
            seen.add(item)
            unique.append(item)
    return tuple(unique)


_PROTECTED_EUNICE_PATHS: Tuple[str, ...] = _build_protected_eunice_paths()


def validate_safe_path(raw_path: str, write_access: bool = False) -> Path:
    """Resolves a path canonically and blocks protected OS or secret paths."""
    if not raw_path or not str(raw_path).strip():
        raise ValueError("Path must be a non-empty string.")

    resolved = Path(os.path.expanduser(raw_path)).resolve()
    normalized = os.path.normcase(str(resolved))

    protected_paths = dict.fromkeys((*_PROTECTED_EUNICE_PATHS, *_build_protected_eunice_paths()))
    for secret_path in protected_paths:
        if normalized == secret_path or normalized.startswith(secret_path + os.sep):
            raise PathSecurityError(f"Access denied to protected EUNICE credential path: {resolved}")

    if write_access:
        if resolved == Path(resolved.anchor):
            raise PathSecurityError(f"Write/delete access denied on drive root: {resolved}")

        for sys_prefix in _PROTECTED_PREFIXES:
            if sys_prefix and (normalized == sys_prefix or normalized.startswith(sys_prefix + os.sep)):
                raise PathSecurityError(f"Write/delete access denied in protected OS directory: {resolved}")

    return resolved


def _check_not_sensitive_path(resolved: Path) -> None:
    """Blocks drive roots, home root, OS directories, secret stores, and sensitive dotfiles."""
    if resolved == Path(resolved.anchor):
        raise PathSecurityError(f"Study vault access denied on drive root: {resolved}")

    try:
        home_dir = Path.home().resolve()
        if resolved == home_dir:
            raise PathSecurityError(
                f"Study vault cannot target user home root directly ({resolved}); select a specific subfolder."
            )
        appdata_dir = (home_dir / "AppData").resolve()
        temp_dir = Path(tempfile.gettempdir()).resolve()
        if resolved.is_relative_to(appdata_dir) and not resolved.is_relative_to(temp_dir):
            raise PathSecurityError(f"Study vault access denied inside AppData directory: {resolved}")
    except PathSecurityError:
        raise
    except Exception:
        pass

    if resolved == _EUNICE_ROOT or resolved.is_relative_to(_EUNICE_ROOT):
        raise PathSecurityError(f"Study vault access denied inside EUNICE application directory: {resolved}")

    normalized = os.path.normcase(str(resolved))
    protected_paths = dict.fromkeys((*_PROTECTED_EUNICE_PATHS, *_build_protected_eunice_paths()))
    for secret_path in protected_paths:
        if normalized == secret_path or normalized.startswith(secret_path + os.sep):
            raise PathSecurityError(f"Access denied to protected EUNICE credential path: {resolved}")

    for sys_prefix in _PROTECTED_PREFIXES:
        if sys_prefix and (normalized == sys_prefix or normalized.startswith(sys_prefix + os.sep)):
            raise PathSecurityError(f"Study vault access denied in protected OS directory: {resolved}")

    for part in resolved.parts:
        if os.path.normcase(part.strip()) in _SENSITIVE_DIR_NAMES:
            raise PathSecurityError(f"Study vault access denied inside sensitive directory '{part}': {resolved}")


def validate_study_vault_root(raw_path: str) -> Path:
    """Validates a user-chosen study folder root before permission registration or scanning."""
    if not raw_path or not str(raw_path).strip():
        raise ValueError("Study vault path must be a non-empty string.")
    resolved = Path(os.path.expanduser(raw_path)).resolve()
    _check_not_sensitive_path(resolved)
    if not resolved.exists():
        raise FileNotFoundError(f"Study vault folder does not exist: {resolved}")
    if not resolved.is_dir():
        raise NotADirectoryError(f"Study vault path must be a directory: {resolved}")
    return resolved


def validate_vault_child(vault_root: Path, candidate: Path) -> Path:
    """Resolves a candidate file inside an approved vault and blocks symlink escapes."""
    root_resolved = vault_root.resolve()
    child_resolved = candidate.resolve()
    if not child_resolved.is_relative_to(root_resolved):
        raise PathSecurityError(f"Symlink or path escape blocked outside study vault: {candidate} -> {child_resolved}")
    _check_not_sensitive_path(child_resolved)
    return child_resolved
