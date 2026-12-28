"""Abstract Contract for Chat & Conversation Services."""
from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Dict, List, Optional

from eunice.core.schemas.contracts import Message
from eunice.core.tasks import TaskRunMode


class IChatService(ABC):
    """Contract defining conversation management and streamed AI turns."""

    @abstractmethod
    async def list_conversations(self, limit: int = 30) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def create_conversation(
        self,
        title: str = "New Chat",
        model_name: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def rename_conversation(self, conversation_id: str, title: str) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def delete_conversation(self, conversation_id: str) -> bool:
        pass

    @abstractmethod
    async def get_messages(self, conversation_id: str, limit: int = 50) -> List[Message]:
        pass

    @abstractmethod
    def stream_turn(
        self,
        conversation_id: str,
        user_text: str,
        model: Optional[str] = None,
        mode: TaskRunMode = TaskRunMode.AUTO,
        images: Optional[List[str]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        pass
