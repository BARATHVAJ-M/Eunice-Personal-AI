"""Encapsulated Web Search, Scraping & Interactive Browser Feature Module."""
from .browser_session import BrowserSession, is_playwright_available
from .connector import WebConnector
from .context_injector import WebContextInjector
from .scraper import WebScraper
from .search_provider import WebSearchProvider
from .url_guard import validate_public_http_url

__all__ = [
    "BrowserSession",
    "WebConnector",
    "WebContextInjector",
    "WebScraper",
    "WebSearchProvider",
    "is_playwright_available",
    "validate_public_http_url",
]
