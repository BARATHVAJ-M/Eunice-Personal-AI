"""Calculates token limits and trims context for small local models."""
from typing import List, Optional
from eunice.core.schemas.contracts import Message


class TokenBudgetManager:
    """Ensures prompt length remains strictly within model limits."""

    _MSG_OVERHEAD_TOKENS = 4

    @staticmethod
    def estimate_tokens(text: Optional[str]) -> int:
        if not text:
            return 0
        # Fast heuristic (~4 chars/token, minimum 1 token for non-empty strings)
        return max(1, (len(text) + 3) // 4)

    @classmethod
    def fit_history(cls, messages: List[Message], max_tokens: int = 2048) -> List[Message]:
        if not messages or max_tokens <= 0:
            return []

        total = 0
        selected: List[Message] = []

        # Traverse in reverse (most recent first)
        for msg in reversed(messages):
            t = cls.estimate_tokens(msg.content) + cls._MSG_OVERHEAD_TOKENS
            if total + t > max_tokens:
                if not selected:
                    # Keep a safely truncated copy of the newest message rather than dropping it
                    max_chars = max(16, (max_tokens - cls._MSG_OVERHEAD_TOKENS) * 4)
                    clipped = msg.model_copy(update={"content": (msg.content or "")[:max_chars]})
                    selected.append(clipped)
                break
            selected.append(msg)
            total += t

        return list(reversed(selected))
