"""Dynamic registry for all app connectors."""
import logging
from typing import Any, Dict, List, Optional
from .base import BaseAppConnector

_reg_log = logging.getLogger("EUNICE.execution.registry")


class ConnectorRegistry:
    """Maintains active canonical app connectors and invisible runtime aliases."""

    def __init__(self):
        self._connectors: Dict[str, BaseAppConnector] = {}
        self._aliases: Dict[str, str] = {}

    def register(self, connector: BaseAppConnector) -> None:
        key = connector.name.strip().lower()
        self._aliases.pop(key, None)
        self._connectors[key] = connector

    def register_alias(self, alias: str, target_name: str) -> None:
        alias_key = (alias or "").strip().lower()
        target_key = (target_name or "").strip().lower()
        if not alias_key or not target_key or alias_key == target_key:
            return
        self._aliases[alias_key] = target_key

    def get(self, name: str) -> Optional[BaseAppConnector]:
        key = (name or "").strip().lower()
        canonical = self._aliases.get(key, key)
        return self._connectors.get(canonical)

    def list_all(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": c.name,
                "description": c.description,
                "capabilities": c.get_capabilities(),
            }
            for c in self._connectors.values()
        ]

    async def shutdown_all(self) -> None:
        """Closes all registered connectors, isolating failures per connector."""
        for connector in list(self._connectors.values()):
            try:
                await connector.close()
            except Exception as exc:
                _reg_log.warning(
                    "Failed closing connector '%s': %s",
                    getattr(connector, "name", type(connector).__name__),
                    exc,
                )


# Global connector registry instance
connector_registry = ConnectorRegistry()
