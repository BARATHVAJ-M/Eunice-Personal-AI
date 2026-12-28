"""Centralized Domain Exception Hierarchy for EUNICE."""
from typing import Any, Dict, Optional


class EuniceBaseException(Exception):
    """Base exception for all EUNICE domain errors."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class OllamaOfflineError(EuniceBaseException):
    """Raised when the local Ollama daemon is unreachable, times out, or returns an error."""
    pass
