"""Injects web search and page content into model prompt context."""
from typing import Dict, List


class WebContextInjector:
    @staticmethod
    def format_search_context(results: List[Dict[str, str]]) -> str:
        if not results:
            return ""
        context = "\n[REAL-TIME WEB INFORMATION]:\n"
        for r in results:
            context += f"- {r.get('snippet')} (Source: {r.get('url')})\n"
        return context
