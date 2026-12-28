"""Shared JSON/Enum parsing helpers for SQLite/PostgreSQL repositories."""
import json
from typing import Any, Optional, Type, TypeVar

from eunice.foundation.utils.logger import logger

_E = TypeVar("_E")


def safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning(f"Corrupt JSON in storage column; using fallback: {exc}")
        return default


def parse_enum(enum_cls: Type[_E], raw: Any, default: _E) -> _E:
    if raw is None:
        return default
    try:
        return enum_cls(raw)
    except ValueError:
        key = str(raw).strip().upper()
        members = getattr(enum_cls, "__members__", {})
        if key in members:
            return members[key]
        logger.warning(f"Unknown {enum_cls.__name__} value {raw!r}; using {default}.")
        return default
