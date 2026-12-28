"""Fast HTML reader that extracts clean readability text with SSRF-safe redirects."""
import re
from urllib.parse import urljoin
import httpx

from .url_guard import validate_public_http_url

_MAX_REDIRECTS = 5
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})


class WebScraper:
    """Fetches public HTTP(S) URLs and strips away ads, scripts, and CSS styling."""

    @staticmethod
    async def fetch_clean_text(url: str, max_chars: int = 1500) -> str:
        current_url = validate_public_http_url(url)
        headers = {"User-Agent": "Mozilla/5.0"}

        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
                res = None
                for _ in range(_MAX_REDIRECTS + 1):
                    res = await client.get(current_url, headers=headers)
                    if res.status_code in _REDIRECT_STATUSES:
                        location = res.headers.get("location")
                        if not location:
                            return ""
                        next_url = urljoin(current_url, location)
                        current_url = validate_public_http_url(next_url)
                        continue
                    break
                else:
                    return f"Failed to fetch content from {url}: exceeded maximum redirects ({_MAX_REDIRECTS})."

                if res is not None and res.status_code == 200:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(res.text, "html.parser")
                    for tag in soup(["script", "style", "nav", "footer", "header"]):
                        tag.decompose()
                    text = soup.get_text(separator=" ")
                    clean = re.sub(r"\s+", " ", text).strip()
                    return clean[:max_chars]
        except ValueError:
            raise
        except Exception as e:
            return f"Failed to fetch content from {url}: {e}"
        return ""
