"""Conversation & Message Repository via IDatabaseDriver."""
import asyncio
import json
import time
from typing import Any, Dict, List, Optional

from eunice.core.schemas.contracts import Message
from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.contracts.conversation_repo import IConversationRepository
from .common import safe_json_loads


class SQLiteConversationRepository(IConversationRepository):
    """Manages chat sessions and messages via IDatabaseDriver (SQLite & PostgreSQL compatible)."""

    def __init__(self, driver: IDatabaseDriver):
        self.driver = driver

    def _create_conversation_sync(
        self,
        conversation_id: str,
        title: str,
        model_name: str,
        is_pinned: bool,
        expires_at: Optional[float],
    ) -> None:
        now = time.time()
        self.driver.execute(
            """
            INSERT INTO conversations
            (conversation_id, title, model_name, is_pinned, expires_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (conversation_id) DO NOTHING
            """,
            (conversation_id, title, model_name, 1 if is_pinned else 0, expires_at, now, now),
        )

    async def create_conversation(
        self,
        conversation_id: str,
        title: str,
        model_name: str,
        is_pinned: bool = False,
        expires_at: Optional[float] = None,
    ) -> None:
        await asyncio.to_thread(
            self._create_conversation_sync,
            conversation_id,
            title,
            model_name,
            is_pinned,
            expires_at,
        )

    async def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        return await asyncio.to_thread(
            self.driver.fetch_one,
            """
            SELECT conversation_id, title, model_name, is_pinned, expires_at, created_at, updated_at
            FROM conversations
            WHERE conversation_id = ?
            """,
            (conversation_id,),
        )

    async def update_conversation(
        self,
        conversation_id: str,
        title: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> None:
        updates: List[str] = []
        params: List[Any] = []
        if title is not None:
            updates.append("title = ?")
            params.append(title)
        if model_name is not None:
            updates.append("model_name = ?")
            params.append(model_name)
        if not updates:
            return
        updates.append("updated_at = ?")
        params.append(time.time())
        params.append(conversation_id)
        await asyncio.to_thread(
            self.driver.execute,
            f"UPDATE conversations SET {', '.join(updates)} WHERE conversation_id = ?",
            tuple(params),
        )

    def _save_message_sync(self, message: Message, expires_at: Optional[float]) -> None:
        now = time.time()
        with self.driver.transaction(immediate=True):
            self._create_conversation_sync(
                message.conversation_id,
                title=message.content[:30] + "...",
                model_name=message.model_name or "default",
                is_pinned=False,
                expires_at=expires_at,
            )
            self.driver.execute(
                """
                UPDATE conversations
                SET updated_at = ?,
                    expires_at = CASE WHEN is_pinned = 1 THEN NULL ELSE COALESCE(?, expires_at) END
                WHERE conversation_id = ?
                """,
                (now, expires_at, message.conversation_id),
            )
            self.driver.execute(
                """
                INSERT INTO messages (message_id, conversation_id, role, content, model_name, timestamp, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message.message_id,
                    message.conversation_id,
                    message.role,
                    message.content,
                    message.model_name,
                    message.timestamp,
                    json.dumps(message.metadata),
                ),
            )

    async def save_message(self, message: Message, expires_at: Optional[float] = None) -> None:
        await asyncio.to_thread(self._save_message_sync, message, expires_at)

    async def get_messages(self, conversation_id: str, limit: int = 50) -> List[Message]:
        if self.driver.dialect == "sqlite":
            query = """
            SELECT message_id, conversation_id, role, content, model_name, timestamp, metadata_json
            FROM (
                SELECT message_id, conversation_id, role, content, model_name, timestamp, metadata_json, rowid AS _ord
                FROM messages
                WHERE conversation_id = ?
                ORDER BY timestamp DESC, rowid DESC
                LIMIT ?
            ) AS recent_msgs
            ORDER BY timestamp ASC, _ord ASC
            """
        else:
            query = """
            SELECT message_id, conversation_id, role, content, model_name, timestamp, metadata_json
            FROM (
                SELECT message_id, conversation_id, role, content, model_name, timestamp, metadata_json
                FROM messages
                WHERE conversation_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            ) AS recent_msgs
            ORDER BY timestamp ASC
            """
        rows = await asyncio.to_thread(self.driver.fetch_all, query, (conversation_id, limit))
        messages: List[Message] = []
        for r in rows:
            meta = safe_json_loads(r.get("metadata_json"), {})
            raw_imgs = None
            if isinstance(meta, dict):
                raw_imgs = meta.get("media_urls") or meta.get("images")
            imgs = [str(i) for i in raw_imgs if i] if isinstance(raw_imgs, list) else []
            messages.append(
                Message(
                    message_id=r["message_id"],
                    conversation_id=r["conversation_id"],
                    role=r["role"],
                    content=r["content"],
                    images=imgs,
                    model_name=r["model_name"],
                    timestamp=r["timestamp"],
                    metadata=meta,
                )
            )
        return messages

    async def list_conversations(self, limit: int = 20) -> List[Dict[str, Any]]:
        query = """
        SELECT conversation_id, title, model_name, is_pinned, expires_at, created_at, updated_at
        FROM conversations
        ORDER BY is_pinned DESC, updated_at DESC
        LIMIT ?
        """
        return await asyncio.to_thread(self.driver.fetch_all, query, (limit,))

    async def delete_conversation(self, conversation_id: str) -> bool:
        count = await asyncio.to_thread(
            self.driver.execute,
            "DELETE FROM conversations WHERE conversation_id = ?",
            (conversation_id,),
        )
        return count > 0

    def _trim_excess_messages_sync(self, conversation_id: str, max_messages: int) -> int:
        row = self.driver.fetch_one(
            "SELECT COUNT(*) AS cnt FROM messages WHERE conversation_id = ?",
            (conversation_id,),
        )
        if int((row or {}).get("cnt") or 0) <= max_messages:
            return 0
        query = """
        DELETE FROM messages
        WHERE conversation_id = ?
          AND message_id NOT IN (
              SELECT message_id FROM messages
              WHERE conversation_id = ?
              ORDER BY timestamp DESC
              LIMIT ?
          )
        """
        return self.driver.execute(query, (conversation_id, conversation_id, max_messages))

    async def trim_excess_messages(self, conversation_id: str, max_messages: int) -> int:
        return await asyncio.to_thread(
            self._trim_excess_messages_sync,
            conversation_id,
            max_messages,
        )

    async def cleanup_expired_conversations(self, current_time: float) -> int:
        query = """
        DELETE FROM conversations
        WHERE is_pinned = 0
          AND expires_at IS NOT NULL
          AND expires_at < ?
        """
        return await asyncio.to_thread(self.driver.execute, query, (current_time,))

    async def set_conversation_pinned(self, conversation_id: str, pinned: bool) -> None:
        query = """
        UPDATE conversations
        SET is_pinned = ?,
            expires_at = CASE WHEN ? = 1 THEN NULL ELSE expires_at END,
            updated_at = ?
        WHERE conversation_id = ?
        """
        pin_int = 1 if pinned else 0
        await asyncio.to_thread(
            self.driver.execute,
            query,
            (pin_int, pin_int, time.time(), conversation_id),
        )
