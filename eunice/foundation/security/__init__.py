"""Foundation Security Guardrails (Filesystem & Vault Path Containment)."""
from eunice.foundation.security.path_guard import (
    PathSecurityError,
    validate_safe_path,
    validate_study_vault_root,
    validate_vault_child,
)

__all__ = [
    "PathSecurityError",
    "validate_safe_path",
    "validate_study_vault_root",
    "validate_vault_child",
]
