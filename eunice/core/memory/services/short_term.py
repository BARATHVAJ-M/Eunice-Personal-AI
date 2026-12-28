"""Short-Term Memory Manager (Middle Layer - 30-day rolling TTL & message caps)."""
import time
from typing import Any, Dict, List
from eunice.core.schemas.contracts import Message
from eunice.core.memory.domain.ports import IShortTermStore
from eunice.core.memory.domain.schemas import MemoryPolicyConfig

_SECONDS_PER_DAY = 86400


class ShortTermMemoryManager:
    """Manages active conversation history, rolling TTL refresh, and message caps."""

    def __init__(self, store: IShortTermStore, policy: MemoryPolicyConfig):
        self._store = store
        self._policy = policy

    def _compute_expiry_timestamp(self, now: float) -> float:
        return now + (self._policy.short_term_ttl_days * _SECONDS_PER_DAY)

    async def record_message(self, message: Message) -> None:
        """Saves a message, refreshes the 30-day rolling TTL, and trims excess history."""
        now = time.time()
        expires_at = self._compute_expiry_timestamp(now)
        await self._store.save_message(message, expires_at=expires_at)
        await self._store.trim_excess_messages(
            conversation_id=message.conversation_id,
            max_messages=self._policy.short_term_max_messages,
        )

    async def get_recent_messages(self, conversation_id: str, limit: int = 20) -> List[Message]:
        """Fetches recent messages for continuing a single conversation."""
        return await self._store.get_messages(conversation_id, limit=limit)

    async def list_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Lists active conversations ordered by most recently updated."""
        return await self._store.list_conversations(limit=limit)

    async def get_conversation(self, conversation_id: str) -> Dict[str, Any] | None:
        """Fetches conversation metadata cleanly through the IShortTermStore port."""
        return await self._store.get_conversation(conversation_id)

    async def pin_conversation(self, conversation_id: str, pinned: bool = True) -> None:
        """Marks a conversation as pinned/saved so TTL cleanup never deletes it."""
        await self._store.set_conversation_pinned(conversation_id, pinned=pinned)

    async def cleanup_expired(self) -> int:
        """Deletes unpinned conversations whose TTL has expired."""
        return await self._store.cleanup_expired_conversations(current_time=time.time())
