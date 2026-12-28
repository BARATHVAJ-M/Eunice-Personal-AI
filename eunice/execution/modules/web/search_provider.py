"""Privacy-Friendly Zero-Key Web Search via DuckDuckGo Lite."""
import urllib.parse
from typing import Dict, List
import httpx

from eunice.foundation.utils.logger import logger


class WebSearchProvider:
    """Zero-API-key search engine."""

    @staticmethod
    async def search(query: str, limit: int = 4) -> List[Dict[str, str]]:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        encoded = urllib.parse.quote_plus(query)
        url = f"https://html.duckduckgo.com/html/?q={encoded}"

        results: List[Dict[str, str]] = []
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
                res = await client.get(url, headers=headers)
                if res.status_code == 200:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(res.text, "html.parser")
                    links = soup.find_all("a", class_="result__snippet", limit=limit)

                    for i, link in enumerate(links):
                        snippet = link.get_text(strip=True)
                        href = link.get("href", "")
                        results.append({
                            "title": f"Result {i + 1}",
                            "snippet": snippet,
                            "url": href,
                        })
        except Exception as e:
            logger.warning(f"Web search error: {e}")

        return results
