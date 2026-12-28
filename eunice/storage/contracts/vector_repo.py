"""Abstract Repository for Semantic Vector Embeddings (RAG & Long-Term Memory)."""
from abc import ABC, abstractmethod
from typing import Any, Collection, Dict, List, Optional
from eunice.core.memory.domain.ports import ILongTermStore


class IVectorRepository(ILongTermStore, ABC):
    """Contract for vector embeddings and hybrid semantic searches."""

    @abstractmethod
    async def upsert_vector(
        self,
        doc_id: str,
        text: str,
        embedding: List[float],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        pass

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

    @abstractmethod
    async def list_vectors(self, category: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def get_vector(self, doc_id: str) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    async def delete_vector(self, doc_id: str) -> bool:
        pass

    @abstractmethod
    async def delete_vectors_by_prefix(self, prefix: str) -> int:
        pass
