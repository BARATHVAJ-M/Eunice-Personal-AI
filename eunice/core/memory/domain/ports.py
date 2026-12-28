"""Abstract Ports for Memory Storage & Embeddings (Inner Layer - Dependency Inversion)."""
from abc import ABC, abstractmethod
from typing import Any, Collection, Dict, List, Optional, Tuple
from eunice.core.schemas.contracts import Message


class IShortTermStore(ABC):
    """Port for ephemeral conversation & message storage."""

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
    async def trim_excess_messages(self, conversation_id: str, max_messages: int) -> int:
        pass

    @abstractmethod
    async def cleanup_expired_conversations(self, current_time: float) -> int:
        pass

    @abstractmethod
    async def set_conversation_pinned(self, conversation_id: str, pinned: bool) -> None:
        pass

    async def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """Optional lookup hook for conversation metadata."""
        return None


class ILongTermStore(ABC):
    """Port for semantic vector & metadata memory storage."""

    @abstractmethod
    async def upsert_vector(
        self,
        doc_id: str,
        text: str,
        embedding: List[float],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        pass

    async def upsert_vectors_batch(self, items: List[Dict[str, Any]]) -> None:
        """Batch upsert hook; implementations may override with a single atomic transaction."""
        for item in items:
            await self.upsert_vector(
                doc_id=item["doc_id"],
                text=item["text"],
                embedding=item.get("embedding") or [],
                metadata=item.get("metadata"),
            )

    @abstractmethod
    async def search_similar(
        self,
        query_embedding: List[float],
        limit: int = 5,
        query_text: Optional[str] = None,
        category: Optional[str] = None,
        vault_id: Optional[str] = None,
        file_ids: Optional[Collection[str]] = None,
    ) -> List[Dict[str, Any]]:
        pass

    async def get_vectors_by_file(
        self,
        vault_id: str,
        file_id: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Optional single-query lookup returning ordered chunks for a study file."""
        return []

    @abstractmethod
    async def list_vectors(self, category: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        pass

    async def get_vector(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """Optional lookup hook to preserve existing document metadata on upsert."""
        return None

    async def count_vectors(
        self,
        category: Optional[str] = None,
        exclude_categories: Optional[Tuple[str, ...]] = None,
    ) -> int:
        """Fast existence/count check before invoking the embedding model."""
        return 1

    async def delete_vectors_by_prefix(self, prefix: str) -> int:
        """Optional bulk cleanup hook for doc_id prefixes (e.g., study vaults)."""
        return 0

    @abstractmethod
    async def delete_vector(self, doc_id: str) -> bool:
        pass


class IEmbeddingProvider(ABC):
    """Port for generating text embeddings."""

    @abstractmethod
    async def get_embedding(self, text: str) -> List[float]:
        pass

    async def get_embeddings_batch(self, texts: List[str], batch_size: int = 16) -> List[List[float]]:
        """Generates embeddings for multiple texts; subclasses may override with true batching."""
        results: List[List[float]] = []
        for text in texts:
            results.append(await self.get_embedding(text))
        return results
