"""Shared Execution Core (Connector Contracts, Declarative Base, Registry & Loader)."""
from .base import ActionSpec, BaseAppConnector, DeclarativeConnector
from .loader import load_default_connectors
from .registry import ConnectorRegistry, connector_registry

__all__ = [
    "ActionSpec",
    "BaseAppConnector",
    "DeclarativeConnector",
    "ConnectorRegistry",
    "connector_registry",
    "load_default_connectors",
]
