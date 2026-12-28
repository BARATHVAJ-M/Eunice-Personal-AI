"""Study Vault & Indexed File Manifest Repository via IDatabaseDriver."""
import asyncio
import time
from typing import Any, Dict, List, Optional

from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.contracts.vault_repo import IVaultRepository


class SQLiteVaultRepository(IVaultRepository):
    """Manages approved read-only study vaults and indexed file manifests."""

    def __init__(self, driver: IDatabaseDriver):
        self.driver = driver

    def _create_or_get_vault_sync(
        self,
        vault_id: str,
        name: str,
        root_path: str,
        max_files: int,
    ) -> Dict[str, Any]:
        existing = self.driver.fetch_one(
            """
            SELECT vault_id, name, root_path, approved_by_user, read_only, max_files,
                   created_at, updated_at, last_indexed_at
            FROM study_vaults
            WHERE root_path = ?
            """,
            (root_path,),
        )
        if existing:
            return existing

        now = time.time()
        self.driver.execute(
            """
            INSERT INTO study_vaults
            (vault_id, name, root_path, approved_by_user, read_only, max_files, created_at, updated_at, last_indexed_at)
            VALUES (?, ?, ?, 1, 1, ?, ?, ?, NULL)
            ON CONFLICT (root_path) DO NOTHING
            """,
            (vault_id, name, root_path, max_files, now, now),
        )
        return self.driver.fetch_one(
            """
            SELECT vault_id, name, root_path, approved_by_user, read_only, max_files,
                   created_at, updated_at, last_indexed_at
            FROM study_vaults
            WHERE root_path = ?
            """,
            (root_path,),
        ) or {
            "vault_id": vault_id,
            "name": name,
            "root_path": root_path,
            "approved_by_user": 1,
            "read_only": 1,
            "max_files": max_files,
            "created_at": now,
            "updated_at": now,
            "last_indexed_at": None,
        }

    async def create_or_get_vault(
        self,
        vault_id: str,
        name: str,
        root_path: str,
        max_files: int = 25,
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._create_or_get_vault_sync,
            vault_id,
            name,
            root_path,
            max_files,
        )

    async def get_vault(self, vault_id: str) -> Optional[Dict[str, Any]]:
        return await asyncio.to_thread(
            self.driver.fetch_one,
            """
            SELECT vault_id, name, root_path, approved_by_user, read_only, max_files,
                   created_at, updated_at, last_indexed_at
            FROM study_vaults
            WHERE vault_id = ?
            """,
            (vault_id,),
        )

    async def get_vault_by_path(self, root_path: str) -> Optional[Dict[str, Any]]:
        return await asyncio.to_thread(
            self.driver.fetch_one,
            """
            SELECT vault_id, name, root_path, approved_by_user, read_only, max_files,
                   created_at, updated_at, last_indexed_at
            FROM study_vaults
            WHERE root_path = ?
            """,
            (root_path,),
        )

    async def list_vaults(self, limit: int = 50) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(
            self.driver.fetch_all,
            """
            SELECT v.vault_id, v.name, v.root_path, v.approved_by_user, v.read_only,
                   v.max_files, v.created_at, v.updated_at, v.last_indexed_at,
                   COUNT(f.file_id) AS file_count,
                   COALESCE(SUM(f.page_count), 0) AS total_pages,
                   COALESCE(SUM(f.chunk_count), 0) AS total_chunks
            FROM study_vaults v
            LEFT JOIN study_files f ON f.vault_id = v.vault_id
            GROUP BY v.vault_id, v.name, v.root_path, v.approved_by_user, v.read_only,
                     v.max_files, v.created_at, v.updated_at, v.last_indexed_at
            ORDER BY v.updated_at DESC
            LIMIT ?
            """,
            (limit,),
        )

    async def update_vault_indexed_at(self, vault_id: str, indexed_at: float) -> None:
        await asyncio.to_thread(
            self.driver.execute,
            """
            UPDATE study_vaults
            SET last_indexed_at = ?, updated_at = ?
            WHERE vault_id = ?
            """,
            (indexed_at, indexed_at, vault_id),
        )

    async def delete_vault(self, vault_id: str) -> bool:
        count = await asyncio.to_thread(
            self.driver.execute,
            "DELETE FROM study_vaults WHERE vault_id = ?",
            (vault_id,),
        )
        return count > 0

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
        now = time.time()
        await asyncio.to_thread(
            self.driver.execute,
            """
            INSERT INTO study_files
            (file_id, vault_id, relative_path, file_sha256, size_bytes, page_count, chunk_count, status, warning_text, indexed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (vault_id, relative_path) DO UPDATE SET
                file_sha256 = EXCLUDED.file_sha256,
                size_bytes = EXCLUDED.size_bytes,
                page_count = EXCLUDED.page_count,
                chunk_count = EXCLUDED.chunk_count,
                status = EXCLUDED.status,
                warning_text = EXCLUDED.warning_text,
                indexed_at = EXCLUDED.indexed_at
            """,
            (
                file_id,
                vault_id,
                relative_path,
                file_sha256,
                int(size_bytes),
                int(page_count),
                int(chunk_count),
                status,
                warning_text,
                now,
            ),
        )

    async def list_vault_files(self, vault_id: str) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(
            self.driver.fetch_all,
            """
            SELECT file_id, vault_id, relative_path, file_sha256, size_bytes,
                   page_count, chunk_count, status, warning_text, indexed_at
            FROM study_files
            WHERE vault_id = ?
            ORDER BY relative_path ASC
            """,
            (vault_id,),
        )

    async def delete_study_file(self, file_id: str) -> bool:
        count = await asyncio.to_thread(
            self.driver.execute,
            "DELETE FROM study_files WHERE file_id = ?",
            (file_id,),
        )
        return count > 0
