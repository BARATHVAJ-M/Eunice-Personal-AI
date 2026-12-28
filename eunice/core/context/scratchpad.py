"""Transient in-memory scratchpad for passing variables between steps."""
import copy
from typing import Any, Dict


class WorkingScratchpad:
    """Holds bounded intermediate outputs for multi-step tasks."""

    def __init__(self, max_vars: int = 64):
        self._variables: Dict[str, Any] = {}
        self._max_vars = max(1, max_vars)

    def set(self, key: str, value: Any) -> None:
        if key not in self._variables and len(self._variables) >= self._max_vars:
            oldest_key = next(iter(self._variables))
            self._variables.pop(oldest_key, None)
        self._variables[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._variables.get(key, default)

    def get_all(self) -> Dict[str, Any]:
        return copy.deepcopy(self._variables)

    def clear(self) -> None:
        self._variables.clear()
