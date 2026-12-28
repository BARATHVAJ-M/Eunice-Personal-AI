"""Interactive headless Playwright browser session with SSRF route guard and compact DOM extraction."""
import asyncio
import importlib.util
import re
from typing import Any, Dict, List, Literal, Optional

from eunice.foundation.utils.logger import logger
from .url_guard import validate_public_http_url

_MAX_ELEMENTS = 40
_MAX_VISIBLE_TEXT_CHARS = 2500
_INDEX_PATTERN = re.compile(r"^\[?(\d+)\]?$")

_EXTRACT_COMPACT_DOM_JS = """
({ maxElements, maxTextChars }) => {
    // Clear previous EUNICE indices
    document.querySelectorAll('[data-eunice-idx]').forEach((el) => {
        el.removeAttribute('data-eunice-idx');
    });

    const selectors = [
        'a[href]',
        'button',
        'input:not([type="hidden"])',
        'select',
        'textarea',
        '[role="button"]',
        '[role="link"]',
        '[tabindex]:not([tabindex="-1"])',
    ].join(', ');

    const isVisible = (el) => {
        const style = window.getComputedStyle(el);
        if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
            return false;
        }
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
    };

    const elements = [];
    const seen = new Set();
    const candidates = document.querySelectorAll(selectors);

    for (const el of candidates) {
        if (elements.length >= maxElements) break;
        if (seen.has(el) || !isVisible(el)) continue;
        seen.add(el);

        const idx = elements.length;
        el.setAttribute('data-eunice-idx', String(idx));

        const tag = el.tagName.toLowerCase();
        const typeAttr = el.getAttribute('type');
        const kind = typeAttr ? `${tag}[${typeAttr}]` : tag;

        const rawLabel = (
            el.getAttribute('aria-label')
            || el.innerText
            || el.textContent
            || el.getAttribute('placeholder')
            || el.getAttribute('name')
            || el.getAttribute('title')
            || el.value
            || ''
        );
        const label = rawLabel.replace(/\\s+/g, ' ').trim().slice(0, 80);

        const extras = [];
        const placeholder = el.getAttribute('placeholder');
        if (placeholder && placeholder.trim() && placeholder.trim() !== label) {
            extras.push(`placeholder="${placeholder.trim().slice(0, 40)}"`);
        }
        if (tag === 'a') {
            const href = el.getAttribute('href');
            if (href) {
                extras.push(`href="${href.trim().slice(0, 60)}"`);
            }
        }
        const suffix = extras.length ? ` (${extras.join(', ')})` : '';
        const labelPart = label ? ` "${label}"` : '';
        elements.push(`[${idx}] ${kind}${labelPart}${suffix}`);
    }

    const rawText = (document.body && document.body.innerText) ? document.body.innerText : '';
    const visibleText = rawText.replace(/\\s+/g, ' ').trim().slice(0, maxTextChars);

    return {
        title: (document.title || '').trim(),
        url: window.location.href || '',
        elements,
        text: visibleText,
    };
}
"""


def is_playwright_available() -> bool:
    """Returns True if playwright and playwright.async_api are importable."""
    try:
        return (
            importlib.util.find_spec("playwright") is not None
            and importlib.util.find_spec("playwright.async_api") is not None
        )
    except (ModuleNotFoundError, ValueError):
        return False


class BrowserSession:
    """
    Per-WebConnector interactive Playwright Chromium session.
    Launches lazily on first open_url() and closes idempotently on close().
    """

    def __init__(self) -> None:
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self._lock: Optional[asyncio.Lock] = None
        self._lock_loop: Optional[asyncio.AbstractEventLoop] = None

    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    @staticmethod
    async def _route_handler(route: Any, request: Any) -> None:
        req_url = str(getattr(request, "url", "") or "")
        if req_url == "about:blank" or req_url.startswith("about:blank#"):
            await route.continue_()
            return
        try:
            validate_public_http_url(req_url)
        except ValueError as exc:
            logger.warning(f"Blocked browser request to '{req_url}': {exc}")
            await route.abort()
            return
        await route.continue_()

    async def _ensure_page_locked(self) -> Any:
        if self._page is not None:
            return self._page

        if not is_playwright_available():
            raise RuntimeError(
                "Playwright is not installed in the active environment. "
                "Install 'playwright' and run 'python -m playwright install chromium'."
            )

        from playwright.async_api import async_playwright

        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(headless=True)
            self._context = await self._browser.new_context()
            await self._context.route("**/*", self._route_handler)
            self._page = await self._context.new_page()
            return self._page
        except Exception:
            await self._close_locked()
            raise

    async def _extract_compact_dom_locked(self) -> Dict[str, Any]:
        if self._page is None:
            raise RuntimeError("No active browser page. Call browse_open first.")
        result: Dict[str, Any] = await self._page.evaluate(
            _EXTRACT_COMPACT_DOM_JS,
            {"maxElements": _MAX_ELEMENTS, "maxTextChars": _MAX_VISIBLE_TEXT_CHARS},
        )
        # Enforce bounds defensively on Python side as well
        elements: List[str] = list(result.get("elements") or [])[:_MAX_ELEMENTS]
        text = str(result.get("text") or "")[:_MAX_VISIBLE_TEXT_CHARS]
        return {
            "title": str(result.get("title") or ""),
            "url": str(result.get("url") or ""),
            "elements": elements,
            "text": text,
        }

    async def open_url(self, url: str) -> Dict[str, Any]:
        validated_url = validate_public_http_url(url)
        async with self._get_lock():
            page = await self._ensure_page_locked()
            await page.goto(validated_url, wait_until="domcontentloaded", timeout=15000)
            return await self._extract_compact_dom_locked()

    async def extract_compact_dom(self) -> Dict[str, Any]:
        async with self._get_lock():
            return await self._extract_compact_dom_locked()

    async def act(
        self,
        action: Literal["click", "fill", "press"],
        target: str,
        value: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with self._get_lock():
            if self._page is None:
                raise RuntimeError("No active browser page. Call browse_open first.")

            action_norm = (action or "").strip().lower()
            if action_norm not in ("click", "fill", "press"):
                raise ValueError(f"Unsupported browser action '{action}'. Expected 'click', 'fill', or 'press'.")

            cleaned_target = (target or "").strip()
            match = _INDEX_PATTERN.match(cleaned_target)

            def _resolve_locator() -> Any:
                if match:
                    return self._page.locator(f'[data-eunice-idx="{match.group(1)}"]').first
                return self._page.locator(cleaned_target).first

            if action_norm == "click":
                if not cleaned_target:
                    raise ValueError("'target' must not be empty for 'click' action.")
                await _resolve_locator().click(timeout=10000)
            elif action_norm == "fill":
                if not cleaned_target:
                    raise ValueError("'target' must not be empty for 'fill' action.")
                if value is None:
                    raise ValueError("'value' must not be None for 'fill' action.")
                await _resolve_locator().fill(value, timeout=10000)
            else:  # press
                key_name = value.strip() if isinstance(value, str) and value.strip() else ""
                if key_name:
                    if cleaned_target:
                        await _resolve_locator().press(key_name, timeout=10000)
                    else:
                        await self._page.keyboard.press(key_name)
                else:
                    if not cleaned_target:
                        raise ValueError("Key name must be provided in 'value' or 'target' for 'press' action.")
                    await self._page.keyboard.press(cleaned_target)

            try:
                await self._page.wait_for_load_state("domcontentloaded", timeout=2000)
            except Exception:
                pass

            try:
                return await self._extract_compact_dom_locked()
            except Exception:
                # Single retry if a triggered navigation destroyed the execution context mid-evaluation
                try:
                    await self._page.wait_for_load_state("domcontentloaded", timeout=3000)
                except Exception:
                    pass
                return await self._extract_compact_dom_locked()

    async def close(self) -> None:
        async with self._get_lock():
            await self._close_locked()

    async def _close_locked(self) -> None:
        page, context, browser, pw = self._page, self._context, self._browser, self._playwright
        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None

        for resource, method_name in (
            (page, "close"),
            (context, "close"),
            (browser, "close"),
            (pw, "stop"),
        ):
            if resource is None:
                continue
            try:
                await getattr(resource, method_name)()
            except Exception as exc:
                logger.debug(f"Ignoring error closing browser resource ({method_name}): {exc}")
