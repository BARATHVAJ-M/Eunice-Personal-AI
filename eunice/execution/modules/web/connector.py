"""Web Connector using shared DeclarativeConnector engine."""
from typing import Any, Dict, Optional

from eunice.core.schemas.contracts import RiskLevel
from eunice.execution.core.base import ActionSpec, DeclarativeConnector
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger
from .browser_session import BrowserSession, is_playwright_available
from .schemas import (
    BrowseActInput,
    BrowseCloseInput,
    BrowseOpenInput,
    ScrapeUrlInput,
    WebSearchInput,
)
from .scraper import WebScraper
from .search_provider import WebSearchProvider


class WebConnector(DeclarativeConnector):
    """Zero-key internet search, SSRF-safe webpage reader, and interactive Playwright browser."""

    def __init__(
        self,
        enable_search: Optional[bool] = None,
        enable_browser: Optional[bool] = None,
        browser_session: Optional[BrowserSession] = None,
    ):
        search_enabled = (
            bool(getattr(settings.features, "enable_web_search", True))
            if enable_search is None
            else bool(enable_search)
        )
        browser_enabled = (
            bool(getattr(settings.features, "enable_browser", False))
            if enable_browser is None
            else bool(enable_browser)
        )

        self.browser_session: BrowserSession = browser_session or BrowserSession()
        actions: Dict[str, ActionSpec] = {}

        if search_enabled:
            actions["search"] = ActionSpec(
                schema=WebSearchInput,
                handler=self._search,
                risk_level=RiskLevel.SAFE,
                description="Searches the web using zero-key DuckDuckGo Lite.",
                is_async=True,
            )
            actions["scrape_url"] = ActionSpec(
                schema=ScrapeUrlInput,
                handler=self._scrape_url,
                risk_level=RiskLevel.ELEVATED,
                description="Fetches a public webpage and extracts clean readable text.",
                is_async=True,
            )

        if browser_enabled:
            if is_playwright_available():
                actions["browse_open"] = ActionSpec(
                    schema=BrowseOpenInput,
                    handler=self._browse_open,
                    risk_level=RiskLevel.ELEVATED,
                    description="Opens a public URL in a headless browser and returns a compact DOM view.",
                    is_async=True,
                )
                actions["browse_act"] = ActionSpec(
                    schema=BrowseActInput,
                    handler=self._browse_act,
                    risk_level=RiskLevel.ELEVATED,
                    description="Performs click, fill, or key press on the active browser page.",
                    is_async=True,
                )
                actions["browse_close"] = ActionSpec(
                    schema=BrowseCloseInput,
                    handler=self._browse_close,
                    risk_level=RiskLevel.SAFE,
                    description="Closes the active interactive browser session.",
                    is_async=True,
                )
            else:
                logger.warning(
                    "enable_browser is True, but Playwright is unavailable. "
                    "Browser actions (browse_open, browse_act, browse_close) are disabled."
                )

        super().__init__(actions)

    async def _search(self, params: WebSearchInput) -> Any:
        results = await WebSearchProvider.search(query=params.query, limit=params.limit)
        return {"query": params.query, "results": results, "count": len(results)}

    async def _scrape_url(self, params: ScrapeUrlInput) -> Any:
        text = await WebScraper.fetch_clean_text(url=params.url, max_chars=params.max_chars)
        return {"url": params.url, "content": text, "chars": len(text)}

    async def _browse_open(self, params: BrowseOpenInput) -> Any:
        return await self.browser_session.open_url(params.url)

    async def _browse_act(self, params: BrowseActInput) -> Any:
        return await self.browser_session.act(
            action=params.action,
            target=params.target,
            value=params.value,
        )

    async def _browse_close(self, _params: BrowseCloseInput) -> Any:
        await self.browser_session.close()
        return {"closed": True}

    async def close(self) -> None:
        await self.browser_session.close()

    @property
    def name(self) -> str:
        return "web"

    @property
    def description(self) -> str:
        return "Provides real-time web search, webpage text extraction, and interactive browser automation."

    def format_error(self, exc: Exception) -> str:
        return f"Web error: {exc}"
