"""Abstract Repository for Conversations and Messages."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from eunice.core.memory.domain.ports import IShortTermStore
from eunice.core.schemas.contracts import Message


class IConversationRepository(IShortTermStore, ABC):
    """Contract for conversation history persistence."""

    @abstractmethod
    async def create_conversation(
        self,
        conversation_id: str,
        title: str,
        model_name: str,
        is_pinned: bool = False,
        expires_at: Optional[float] = None,
    ) -> None:
        pass

    @abstractmethod
    async def save_message(self, message: Message, expires_at: Optional[float] = None) -> None:
        pass

    @abstractmethod
    async def get_messages(self, conversation_id: str, limit: int = 50) -> List[Message]:
        pass

    @abstractmethod
    async def list_conversations(self, limit: int = 20) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    async def update_conversation(
        self,
        conversation_id: str,
        title: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> None:
        pass

    @abstractmethod
    async def delete_conversation(self, conversation_id: str) -> bool:
        pass

    @abstractmethod
    async def trim_excess_messages(self, conversation_id: str, max_messages: int) -> int:
        pass

    @abstractmethod
    async def cleanup_expired_conversations(self, current_time: float) -> int:
        pass

    @abstractmethod
    async def set_conversation_pinned(self, conversation_id: str, pinned: bool) -> None:
        pass
