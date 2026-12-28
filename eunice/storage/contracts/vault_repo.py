"""Abstract Repository for Approved Study Vaults & Indexed Document Manifests."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class IVaultRepository(ABC):
    """Contract for user-approved read-only document vaults and file manifests."""

    @abstractmethod
    async def create_or_get_vault(
        self,
        vault_id: str,
        name: str,
        root_path: str,
        max_files: int = 25,
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def get_vault(self, vault_id: str) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    async def get_vault_by_path(self, root_path: str) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    async def list_vaults(self, limit: int = 50) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def update_vault_indexed_at(self, vault_id: str, indexed_at: float) -> None:
        pass

    @abstractmethod
    async def delete_vault(self, vault_id: str) -> bool:
        pass

    @abstractmethod
    async def upsert_study_file(
        self,
        file_id: str,
        vault_id: str,
        relative_path: str,
        file_sha256: str,
        size_bytes: int,
        page_count: int,
        chunk_count: int,
        status: str,
        warning_text: Optional[str] = None,
    ) -> None:
        pass

    @abstractmethod
    async def list_vault_files(self, vault_id: str) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def delete_study_file(self, file_id: str) -> bool:
        pass
