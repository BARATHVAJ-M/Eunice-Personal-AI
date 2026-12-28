"""Feature-flag aware loader registering built-in execution modules."""
from typing import Callable, List, Optional, Tuple

from eunice.foundation.config import Settings, settings as default_settings
from .base import BaseAppConnector
from .registry import ConnectorRegistry


def load_default_connectors(
    registry: ConnectorRegistry,
    cfg: Optional[Settings] = None,
) -> int:
    """Registers enabled built-in execution modules cleanly into the ConnectorRegistry."""
    active_cfg = cfg or default_settings

    from eunice.execution.modules.desktop import DesktopConnector
    from eunice.execution.modules.gmail import GmailConnector
    from eunice.execution.modules.os import OSConnector
    from eunice.execution.modules.web import WebConnector

    enable_gmail = bool(getattr(active_cfg.features, "enable_gmail", True))
    enable_gmail_mcp = bool(getattr(active_cfg.features, "enable_gmail_mcp", True))
    enable_os = bool(getattr(active_cfg.features, "enable_os", True))
    enable_desktop = bool(getattr(active_cfg.features, "enable_desktop", True))
    enable_search = bool(getattr(active_cfg.features, "enable_web_search", True))
    enable_browser = bool(getattr(active_cfg.features, "enable_browser", False))
    enable_canva = bool(getattr(active_cfg.features, "enable_canva_mcp", False))

    def _gmail_factory() -> BaseAppConnector:
        if enable_gmail_mcp:
            from eunice.execution.mcp.gmail import GmailMCPConnector

            return GmailMCPConnector()
        return GmailConnector()

    candidates: List[Tuple[bool, Callable[[], BaseAppConnector]]] = [
        (enable_gmail, _gmail_factory),
        (enable_os, OSConnector),
        (enable_desktop, DesktopConnector),
        (
            enable_search or enable_browser,
            lambda: WebConnector(
                enable_search=enable_search,
                enable_browser=enable_browser,
            ),
        ),
    ]

    if enable_canva:
        from eunice.execution.mcp.canva import CanvaMCPConnector

        candidates.append((True, CanvaMCPConnector))

    for enabled, factory in candidates:
        if not enabled:
            continue
        instance = factory()
        if not registry.get(instance.name):
            registry.register(instance)

    if registry.get("os") is not None:
        registry.register_alias("system", "os")
        registry.register_alias("filesystem", "os")
        registry.register_alias("terminal", "os")

    return len(registry.list_all())
