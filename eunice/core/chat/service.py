"""Chat & Conversation Orchestration Service (Transport-Agnostic, SRP)."""
import asyncio
import re
from typing import Any, AsyncGenerator, Dict, List, Optional, Set
import uuid

from eunice.core.documents.ocr import extract_text_from_base64_images
from eunice.core.memory import UnifiedMemoryService
from eunice.core.schemas.contracts import Message
from eunice.core.schemas.events import EventType
from eunice.core.soul import SoulService, soul_service as default_soul_service
from eunice.core.tasks import TaskManagerService, TaskRunMode
from eunice.foundation.utils.logger import logger
from eunice.models import OllamaClient, OllamaConnectionError, RouteIntent, TrafficCopRouter
from eunice.storage.contracts.conversation_repo import IConversationRepository
from .contracts import IChatService


class ChatService(IChatService):
    """Coordinates conversation sessions, Soul+Memory prompts, and streamed LLM turns."""

    def __init__(
        self,
        memory_service: UnifiedMemoryService,
        conv_repo: IConversationRepository,
        ollama_client: OllamaClient,
        task_service: Optional[TaskManagerService] = None,
        soul_svc: Optional[SoulService] = None,
        history_limit: int = 20,
        media_store: Optional[Any] = None,
    ):
        self._memory = memory_service
        self._conv_repo = conv_repo
        self._ollama = ollama_client
        self._task_service = task_service
        self._soul = soul_svc or default_soul_service
        self._history_limit = history_limit
        self._media_store = media_store
        self._bg_sync_tasks: Set[asyncio.Task] = set()

    async def list_conversations(self, limit: int = 30) -> List[Dict[str, Any]]:
        return await self._conv_repo.list_conversations(limit=limit)

    async def create_conversation(
        self,
        title: str = "New Chat",
        model_name: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        conv_id = (conversation_id or "").strip() or f"conv-{uuid.uuid4().hex[:10]}"
        resolved_model = await self._ollama.resolve_chat_model(model_name)
        clean_title = (title or "").strip() or "New Chat"
        await self._conv_repo.create_conversation(
            conversation_id=conv_id,
            title=clean_title,
            model_name=resolved_model,
        )
        return await self._conv_repo.get_conversation(conv_id) or {
            "conversation_id": conv_id,
            "title": clean_title,
            "model_name": resolved_model,
            "is_pinned": 0,
        }

    async def rename_conversation(self, conversation_id: str, title: str) -> Dict[str, Any]:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Conversation title cannot be empty.")

        existing = await self._conv_repo.get_conversation(conversation_id)
        if not existing:
            raise LookupError(f"Conversation '{conversation_id}' not found.")

        await self._conv_repo.update_conversation(conversation_id=conversation_id, title=clean_title)
        if existing.get("is_pinned"):
            recent = await self._memory.short_term.get_recent_messages(conversation_id, limit=1)
            if recent:
                await self._memory.save_conversation_to_long_term(conversation_id, title=clean_title)

        return await self._conv_repo.get_conversation(conversation_id) or {
            **existing,
            "title": clean_title,
        }

    async def get_messages(self, conversation_id: str, limit: int = 50) -> List[Message]:
        return await self._memory.short_term.get_recent_messages(conversation_id, limit=limit)

    def _resolve_media_store(self):
        if self._media_store is not None:
            return self._media_store
        try:
            from eunice.storage import db_factory

            return db_factory.get_media_store()
        except Exception:
            return None

    async def delete_conversation(self, conversation_id: str) -> bool:
        deleted = await self._conv_repo.delete_conversation(conversation_id)
        if deleted:
            await self._memory.long_term.forget(f"chat-{conversation_id}")
            media_store = self._resolve_media_store()
            if media_store is not None:
                await asyncio.to_thread(media_store.delete_conversation_media, conversation_id)
        return deleted

    async def _ensure_and_title_conversation(
        self,
        conversation_id: str,
        first_user_text: str,
        model_name: str,
    ) -> None:
        existing = await self._conv_repo.get_conversation(conversation_id)
        snippet = first_user_text.strip()
        auto_title = snippet[:36] + ("..." if len(snippet) > 36 else "")
        if not existing:
            await self._conv_repo.create_conversation(
                conversation_id=conversation_id,
                title=auto_title or "New Chat",
                model_name=model_name,
            )
            return

        current_title = (existing.get("title") or "").strip()
        new_title = auto_title if current_title in ("", "New Chat") else None
        new_model = model_name if existing.get("model_name") != model_name else None
        if new_title or new_model:
            await self._conv_repo.update_conversation(
                conversation_id=conversation_id,
                title=new_title,
                model_name=new_model,
            )

    async def _prepare_user_turn(
        self,
        conversation_id: str,
        user_text: str,
        model: Optional[str],
        images: Optional[List[str]] = None,
    ) -> str:
        selected_model = await self._ollama.resolve_chat_model(model)
        await self._ensure_and_title_conversation(conversation_id, user_text, selected_model)
        clean_images = [str(img).strip() for img in (images or []) if str(img).strip()][:4]
        media_urls: List[str] = []
        if clean_images:
            media_store = self._resolve_media_store()
            if media_store is not None:
                try:
                    media_urls = await asyncio.to_thread(
                        media_store.save_base64_images,
                        conversation_id,
                        clean_images,
                    )
                except Exception as exc:
                    logger.warning(f"Media store save skipped: {exc}")

        metadata = {"media_urls": media_urls} if media_urls else ({"images": clean_images} if clean_images else {})
        user_msg = Message(
            conversation_id=conversation_id,
            role="user",
            content=user_text,
            images=clean_images,
            model_name=selected_model,
            metadata=metadata,
        )
        await self._memory.short_term.record_message(user_msg)
        return selected_model

    def _should_run_task(self, user_text: str, model: str, mode: TaskRunMode) -> bool:
        if self._task_service is None:
            return False
        if mode == TaskRunMode.TASK:
            return True
        if mode == TaskRunMode.CHAT:
            return False
        route = TrafficCopRouter.decide_route(user_text, requested_model=model)
        return route.intent == RouteIntent.TASK

    _VISION_MEMORY_RE = re.compile(
        r"\b(remember|memory|memories|saved|my\s+name|my\s+project|earlier|before|last\s+time)\b",
        re.IGNORECASE,
    )
    _PURE_OCR_REQUEST_RE = re.compile(
        r"\b(ocr|extract\s+text|read\s+(?:all\s+|the\s+)?text|copy\s+text|transcribe\s+(?:the\s+)?text)\b",
        re.IGNORECASE,
    )
    _VISUAL_INSPECTION_RE = re.compile(
        r"\b(color|colour|describe|explain|what\s+is\s+in|object|objects|layout|design|logo|photo|picture|scene)\b",
        re.IGNORECASE,
    )

    async def _build_ollama_messages(
        self,
        conversation_id: str,
        user_text: str,
        active_images: Optional[List[str]] = None,
    ) -> tuple[List[Dict[str, Any]], bool]:
        has_images = bool(active_images)
        skip_memory = has_images and not self._VISION_MEMORY_RE.search(user_text or "")
        hist_limit = min(self._history_limit, 4) if has_images else self._history_limit
        ctx_limit = 4096 if has_images else None

        async def _empty_str() -> str:
            return ""

        system_prompt, memory_context, history, ocr_text = await asyncio.gather(
            asyncio.to_thread(self._soul.build_chat_prompt),
            _empty_str() if skip_memory else self._memory.build_memory_context(
                user_text,
                conversation_id=conversation_id,
            ),
            self._memory.short_term.get_recent_messages(
                conversation_id,
                limit=hist_limit,
            ),
            asyncio.to_thread(extract_text_from_base64_images, list(active_images or []))
            if has_images
            else _empty_str(),
        )
        if memory_context:
            system_prompt = f"{system_prompt}\n\n{memory_context}"
        if ocr_text:
            clipped_ocr = ocr_text[:3000] + ("..." if len(ocr_text) > 3000 else "")
            system_prompt = (
                f"{system_prompt}\n\n"
                f"[Offline OCR Extracted Text from Attached Image(s)]:\n{clipped_ocr}"
            )

        pure_ocr_only = (
            has_images
            and bool(ocr_text)
            and bool(self._PURE_OCR_REQUEST_RE.search(user_text or ""))
            and not self._VISUAL_INSPECTION_RE.search(user_text or "")
        )

        if history and history[-1].role == "user":
            if has_images and not pure_ocr_only:
                history[-1] = history[-1].model_copy(update={"images": list(active_images or [])})
            elif pure_ocr_only and getattr(history[-1], "images", None):
                history[-1] = history[-1].model_copy(update={"images": []})

        fitted = TrafficCopRouter.fit_messages(
            system_prompt=system_prompt,
            history=history,
            num_ctx=ctx_limit,
        )
        return fitted, (has_images and not pure_ocr_only)

    async def shutdown(self) -> None:
        """Cancels and awaits pending background pinned-chat memory sync tasks."""
        pending = [t for t in self._bg_sync_tasks if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._bg_sync_tasks.clear()

    async def _sync_if_pinned(self, conversation_id: str) -> None:
        """Automatically keeps an already-saved conversation synced in Long-Term Memory."""
        try:
            conv = await self._conv_repo.get_conversation(conversation_id)
            if conv and conv.get("is_pinned"):
                await self._memory.save_conversation_to_long_term(
                    conversation_id,
                    title=str(conv.get("title") or ""),
                )
        except Exception as exc:
            logger.warning(f"Auto-sync of saved conversation '{conversation_id}' skipped: {exc}")

    def _schedule_pinned_sync(self, conversation_id: str) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._sync_if_pinned(conversation_id))
        self._bg_sync_tasks.add(task)

        def _done(done_task: asyncio.Task) -> None:
            self._bg_sync_tasks.discard(done_task)
            if not done_task.cancelled():
                exc = done_task.exception()
                if exc is not None:
                    logger.warning(f"Background pinned-chat sync error: {exc}")

        task.add_done_callback(_done)

    async def _save_assistant_reply(
        self,
        conversation_id: str,
        reply_text: str,
        model_name: str,
        aborted: bool = False,
        defer_pinned_sync: bool = True,
    ) -> None:
        cleaned = reply_text.strip()
        if not cleaned:
            return
        msg = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=cleaned,
            model_name=model_name,
            metadata={"aborted": True} if aborted else {},
        )
        await self._memory.short_term.record_message(msg)
        if defer_pinned_sync:
            self._schedule_pinned_sync(conversation_id)
        else:
            await self._sync_if_pinned(conversation_id)

    async def _stream_task_turn(
        self,
        conversation_id: str,
        goal: str,
        model_name: str,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        summary_text = ""
        aborted = False
        try:
            async for event in self._task_service.execute_goal(
                goal=goal,
                conversation_id=conversation_id,
                model_name=model_name,
            ):
                if event.event_type == EventType.TOKEN_STREAM.value:
                    chunk = str(event.payload.get("content") or "")
                    if chunk:
                        summary_text += chunk
                        yield {"type": "token", "content": chunk}
                    continue
                if event.event_type == EventType.CLARIFICATION_NEEDED.value:
                    clarification = str(event.payload.get("message") or "").strip()
                    if clarification:
                        summary_text = clarification
                        yield {"type": "token", "content": clarification}
                    continue
                if "summary" in event.payload and event.payload["summary"]:
                    summary_text = str(event.payload["summary"])
                elif event.event_type == EventType.ERROR.value:
                    summary_text = str(event.payload.get("message", "Task error."))
                yield event.model_dump()
        except asyncio.CancelledError:
            aborted = True
            if summary_text:
                await asyncio.shield(
                    self._save_assistant_reply(
                        conversation_id, summary_text, model_name, aborted=True, defer_pinned_sync=False
                    )
                )
            raise
        except Exception as exc:
            err_msg = str(exc) or "Task execution failed unexpectedly."
            summary_text = err_msg
            yield {"type": "error", "message": err_msg}
            await self._save_assistant_reply(conversation_id, summary_text, model_name)
            return

        if not aborted:
            await self._save_assistant_reply(conversation_id, summary_text, model_name)

    async def _stream_chat_turn(
        self,
        conversation_id: str,
        user_text: str,
        model_name: str,
        active_images: Optional[List[str]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        full_reply: List[str] = []
        thinking_buf: List[str] = []
        aborted = False

        try:
            yield {
                "event_type": EventType.STATUS_UPDATE.value,
                "conversation_id": conversation_id,
                "payload": {
                    "conversation_id": conversation_id,
                    "stage": "memory_recall",
                    "message": "Recalling relevant memories & context...",
                },
            }
            messages, uses_vision_images = await self._build_ollama_messages(
                conversation_id, user_text, active_images=active_images
            )
            yield {
                "event_type": EventType.STATUS_UPDATE.value,
                "conversation_id": conversation_id,
                "payload": {
                    "conversation_id": conversation_id,
                    "stage": "thinking",
                    "message": f"Thinking with {model_name}...",
                },
            }

            vision_ctx = 4096 if (uses_vision_images or active_images) else None
            if hasattr(self._ollama, "chat_stream_events"):
                async for ev in self._ollama.chat_stream_events(
                    messages, model=model_name, context_window=vision_ctx
                ):
                    ev_type = ev.get("type")
                    chunk = ev.get("content") or ""
                    if not chunk:
                        continue
                    if ev_type == "thinking":
                        thinking_buf.append(chunk)
                        snippet = "".join(thinking_buf)[-240:].strip()
                        yield {
                            "event_type": EventType.STATUS_UPDATE.value,
                            "conversation_id": conversation_id,
                            "payload": {
                                "conversation_id": conversation_id,
                                "stage": "thinking",
                                "message": f"Thinking with {model_name}...",
                                "thinking_text": snippet,
                            },
                        }
                    else:
                        full_reply.append(chunk)
                        yield {"type": "token", "content": chunk}
            else:
                async for chunk in self._ollama.chat_stream(
                    messages, model=model_name, context_window=vision_ctx
                ):
                    full_reply.append(chunk)
                    yield {"type": "token", "content": chunk}
        except asyncio.CancelledError:
            aborted = True
            await asyncio.shield(
                self._save_assistant_reply(
                    conversation_id, "".join(full_reply), model_name, aborted=True, defer_pinned_sync=False
                )
            )
            raise
        except OllamaConnectionError as exc:
            yield {"type": "error", "message": str(exc)}
            return
        except Exception as exc:
            logger.error(f"Unexpected chat streaming error: {exc}")
            yield {"type": "error", "message": str(exc) or "Chat streaming failed."}
            return

        if not aborted:
            await self._save_assistant_reply(
                conversation_id,
                "".join(full_reply),
                model_name,
                aborted=False,
            )

    async def stream_turn(
        self,
        conversation_id: str,
        user_text: str,
        model: Optional[str] = None,
        mode: TaskRunMode = TaskRunMode.AUTO,
        images: Optional[List[str]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        cleaned = (user_text or "").strip()
        clean_images = [str(img).strip() for img in (images or []) if str(img).strip()][:4]
        if not cleaned and not clean_images:
            yield {"type": "error", "message": "Message or image cannot be empty."}
            return
        if not cleaned and clean_images:
            cleaned = "Describe and analyze the attached image."

        try:
            selected_model = await self._prepare_user_turn(
                conversation_id, cleaned, model, images=clean_images
            )
        except Exception as exc:
            logger.error(f"Failed preparing turn for '{conversation_id}': {exc}")
            yield {"type": "error", "message": str(exc) or "Failed to prepare chat turn."}
            return

        # Attached images must go through multimodal vision chat rather than text-only task planning
        if not clean_images and self._should_run_task(cleaned, selected_model, mode):
            async for frame in self._stream_task_turn(conversation_id, cleaned, selected_model):
                yield frame
            return

        async for frame in self._stream_chat_turn(
            conversation_id, cleaned, selected_model, active_images=clean_images
        ):
            yield frame
