"""Lean Traffic Cop Router, Tool-Menu Pre-Filter & Context Window Fitter for Local Models."""
import re
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional
from pydantic import BaseModel

from eunice.core.context.token_budget import TokenBudgetManager
from eunice.core.schemas.contracts import Message
from eunice.foundation.config import settings


class RouteIntent(str, Enum):
    CHAT = "CHAT"
    TASK = "TASK"


class RouteDecision(BaseModel):
    intent: RouteIntent
    selected_model: str
    reason: str


# Explicit task trigger: shift to TASK in AUTO mode only when the user says/mentions "task"
_EXPLICIT_TASK_RE = re.compile(r"\btask\b", re.IGNORECASE)
_NON_IMPERATIVE_TASK_RE = re.compile(
    r"^\s*(?:what\s+is|define|explain)\s+(?:a\s+)?task\b",
    re.IGNORECASE,
)

# Domain-level regex table for pre-filtering the planner's tool menu
_TOOL_DOMAIN_PATTERNS: Dict[str, tuple[str, ...]] = {
    "gmail": (
        r"\b(e-?mails?|gmails?|inbox|unread|mails?|drafts?|reply|replies|recipient|subject)\b",
    ),
    "os": (
        r"\b(file|files|folder|folders|directory|path|read|write|delete|save|list|ocr|screenshot|"
        r"pdf|pdfs|study|vault|syllabus|quiz|exam|material|materials|notes|document|documents|"
        r"battery|ram|cpu|disk|memory|process|processes|telemetry|system|"
        r"terminal|powershell|cmd|command|run\s+script)\b",
        r"(?:[a-zA-Z]:\\|\.(?:pdf|txt|md|docx?|xlsx?|csv|json|py|log|ya?ml|png|jpe?g|webp)\b)",
    ),
    "web": (
        r"\b(web|search|online|google|scrape|browse|browser|url|website|webpage|http|https|playwright|link)\b",
        r"\b[a-z0-9-]+\.(?:com|org|net|io|dev|ai|edu|gov|in)\b",
    ),
    "desktop": (
        r"\b(app|application|program|window|windows|focus|click|hotkey|shortcut|desktop|"
        r"ui\s+tree|notepad|calculator|chrome|edge|word|excel|vscode|whatsapp|type|screen|open|launch)\b",
    ),
    "canva": (
        r"\b(canva|poster|banner|flyer|thumbnail|design|logo|template)\b",
    ),
}

class TrafficCopRouter:
    """Classifies Chat vs Task intent, pre-filters candidate tools, and fits messages inside num_ctx."""

    @staticmethod
    def select_candidate_tools(
        user_goal: str,
        available_tools: Optional[Iterable[str]] = None,
    ) -> List[str]:
        """Pre-filters tool contracts relevant to user_goal; returns all available tools if ambiguous."""
        text = (user_goal or "").lower().strip()
        avail = [str(t).strip().lower() for t in available_tools if str(t).strip()] if available_tools else []
        avail_set = set(avail)

        matched: List[str] = []
        for tool_name, patterns in _TOOL_DOMAIN_PATTERNS.items():
            if avail_set and tool_name not in avail_set:
                continue
            if any(re.search(pat, text) for pat in patterns):
                matched.append(tool_name)

        if "send" in re.findall(r"[a-z]+", text) and not matched:
            for fallback_tool in ("gmail", "desktop"):
                if (not avail_set or fallback_tool in avail_set) and fallback_tool not in matched:
                    matched.append(fallback_tool)

        if not matched:
            return avail or list(_TOOL_DOMAIN_PATTERNS.keys())
        return matched

    @staticmethod
    def decide_route(user_message: str, requested_model: Optional[str] = None) -> RouteDecision:
        text = (user_message or "").strip()
        model = requested_model or settings.models.default_model

        if _EXPLICIT_TASK_RE.search(text) and not _NON_IMPERATIVE_TASK_RE.search(text):
            return RouteDecision(
                intent=RouteIntent.TASK,
                selected_model=model,
                reason="Matched explicit 'task' mention",
            )

        return RouteDecision(
            intent=RouteIntent.CHAT,
            selected_model=model,
            reason="General conversation",
        )

    @staticmethod
    def fit_messages(
        system_prompt: str,
        history: List[Message],
        num_ctx: Optional[int] = None,
        reserve_ratio: float = 0.25,
    ) -> List[Dict[str, Any]]:
        """Reserves reply space and Soul prompt tokens, then trims older history to fit num_ctx."""
        ctx_limit = num_ctx or settings.models.context_window
        max_input_tokens = max(512, int(ctx_limit * (1.0 - reserve_ratio)))
        system_tokens = TokenBudgetManager.estimate_tokens(system_prompt)
        history_budget = max(256, max_input_tokens - system_tokens)

        fitted = TokenBudgetManager.fit_history(history, max_tokens=history_budget)
        latest_image_idx = -1
        for idx, m in enumerate(fitted):
            raw_imgs = getattr(m, "images", None) or []
            if any(not str(img).startswith(("/api/", "http://", "https://")) for img in raw_imgs):
                latest_image_idx = idx

        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for idx, m in enumerate(fitted):
            entry: Dict[str, Any] = {"role": m.role, "content": m.content}
            if idx == latest_image_idx and m.images:
                b64_imgs = [
                    str(img) for img in m.images
                    if not str(img).startswith(("/api/", "http://", "https://"))
                ]
                if b64_imgs:
                    entry["images"] = b64_imgs
            messages.append(entry)
        return messages
