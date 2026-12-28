"""Secret & Sensitive Data Guard for Long-Term Memory (Inner Layer)."""
import re
from typing import Optional, Tuple


_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)\b(api[_-]?key|secret[_-]?key|app[_-]?password|password|passwd|token)\s*[:=]\s*\S+"),
    re.compile(r"(?i)\b(sk-[a-z0-9_-]{16,}|ghp_[a-z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,})\b"),
    re.compile(r"(?i)-----BEGIN\s+(?:RSA|OPENSSH|EC|PRIVATE)\s+KEY-----"),
    re.compile(r"(?i)\bGMAIL_APP_PASSWORD\b|\bEUNICE_SECRET_KEY\b"),
)


def validate_safe_memory_text(text: Optional[str]) -> Tuple[bool, str]:
    """
    Checks whether text is safe to persist in long-term memory.
    Returns (is_safe, reason).
    """
    if not text or not isinstance(text, str):
        return False, "Cannot save empty memory text."
    cleaned = text.strip()
    if not cleaned:
        return False, "Cannot save empty memory text."

    for pattern in _SENSITIVE_PATTERNS:
        if pattern.search(cleaned):
            return False, "Blocked: text appears to contain a password, API key, or private secret."

    return True, "OK"


def redact_sensitive_text(text: Optional[str]) -> str:
    """Redacts accidental secret-like values before saving conversation snapshots."""
    if not text or not isinstance(text, str):
        return ""
    redacted = text
    for pattern in _SENSITIVE_PATTERNS:
        redacted = pattern.sub("***REDACTED***", redacted)
    return redacted
