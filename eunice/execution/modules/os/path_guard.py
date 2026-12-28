"""Backwards-compatible re-export shim for foundation security path_guard."""
from eunice.foundation.security.path_guard import (
    _SENSITIVE_DIR_NAMES,
    _PROTECTED_EUNICE_PATHS,
    _PROTECTED_PREFIXES,
    _EUNICE_ROOT,
    PathSecurityError,
    validate_safe_path,
    validate_study_vault_root,
    validate_vault_child,
)

__all__ = [
    "_SENSITIVE_DIR_NAMES",
    "_PROTECTED_EUNICE_PATHS",
    "_PROTECTED_PREFIXES",
    "_EUNICE_ROOT",
    "PathSecurityError",
    "validate_safe_path",
    "validate_study_vault_root",
    "validate_vault_child",
]
