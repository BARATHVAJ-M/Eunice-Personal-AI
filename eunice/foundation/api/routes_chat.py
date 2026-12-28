"""Chat, Conversation Session, Short-Term History & Long-Term Memory Endpoints."""
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from eunice.core.chat import IChatService
from eunice.core.memory import MemoryCategory, UnifiedMemoryService
from eunice.core.tasks import TaskRunMode
from eunice.foundation.api.sse import sse_response
from eunice.foundation.bootstrap.runtime import app_runtime
from eunice.storage import db_factory

router = APIRouter(tags=["Chat & Memory"])


class ChatRequest(BaseModel):
    conversation_id: str
    message: str = ""
    images: List[str] = Field(default_factory=list)
    model: Optional[str] = None
    mode: TaskRunMode = TaskRunMode.AUTO


class CreateConversationRequest(BaseModel):
    title: str = "New Chat"
    model_name: Optional[str] = None
    conversation_id: Optional[str] = None


class SaveMemoryRequest(BaseModel):
    content: str
    category: MemoryCategory = MemoryCategory.FACT


class SaveConversationRequest(BaseModel):
    title: str = ""


class RenameConversationRequest(BaseModel):
    title: str


def _require_memory_service() -> UnifiedMemoryService:
    if app_runtime.memory_service is None:
        raise HTTPException(status_code=503, detail="Memory service not initialized. Boot system first.")
    return app_runtime.memory_service


def _require_chat_service() -> IChatService:
    if app_runtime.chat_service is None:
        raise HTTPException(status_code=503, detail="Chat service not initialized. Boot system first.")
    return app_runtime.chat_service


@router.post("/chat")
async def chat_endpoint(req: ChatRequest):
    chat = _require_chat_service()
    return sse_response(
        chat.stream_turn(
            conversation_id=req.conversation_id,
            user_text=req.message,
            images=req.images,
            model=req.model,
            mode=req.mode,
        )
    )


@router.get("/conversations")
async def list_conversations(limit: int = Query(default=30, ge=1, le=200)):
    chat = _require_chat_service()
    return await chat.list_conversations(limit=limit)


@router.post("/conversations")
async def create_conversation(payload: Optional[CreateConversationRequest] = None):
    chat = _require_chat_service()
    req = payload or CreateConversationRequest()
    return await chat.create_conversation(
        title=req.title,
        model_name=req.model_name,
        conversation_id=req.conversation_id,
    )


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(conversation_id: str, payload: RenameConversationRequest):
    chat = _require_chat_service()
    try:
        return await chat.rename_conversation(conversation_id=conversation_id, title=payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str):
    chat = _require_chat_service()
    deleted = await chat.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Conversation '{conversation_id}' not found.")
    return {"status": "deleted", "conversation_id": conversation_id}


@router.get("/conversations/{conversation_id}/messages")
async def get_conversation_messages(conversation_id: str, limit: int = Query(default=50, ge=1, le=200)):
    chat = _require_chat_service()
    messages = await chat.get_messages(conversation_id, limit=limit)
    return [m.model_dump() for m in messages]


@router.post("/conversations/{conversation_id}/save")
async def save_conversation_to_long_term(conversation_id: str, payload: Optional[SaveConversationRequest] = None):
    """Explicit user action to pin a conversation and save it to Long-Term Memory."""
    memory = _require_memory_service()
    title = payload.title if payload else ""
    try:
        record = await memory.save_conversation_to_long_term(conversation_id, title=title)
        return {"status": "saved", "record": record.model_dump()}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/conversations/{conversation_id}/unpin")
async def unpin_conversation_from_long_term(conversation_id: str):
    """Removes a conversation's saved long-term memory snapshot and unpins it."""
    memory = _require_memory_service()
    conv = await memory.short_term.get_conversation(conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail=f"Conversation '{conversation_id}' not found.")
    await memory.forget_memory(f"chat-{conversation_id}")
    await memory.short_term.pin_conversation(conversation_id, pinned=False)
    return {"status": "unpinned", "conversation_id": conversation_id}


@router.get("/memories")
async def list_long_term_memories(
    category: Optional[MemoryCategory] = None,
    limit: int = Query(default=50, ge=1, le=200),
):
    memory = _require_memory_service()
    records = await memory.long_term.list_memories(category=category, limit=limit)
    return [r.model_dump() for r in records]


@router.post("/memories")
async def save_long_term_memory(payload: SaveMemoryRequest):
    """Explicit user action to save a Fact or Skill into Long-Term Memory."""
    memory = _require_memory_service()
    try:
        record = await memory.long_term.save_memory(content=payload.content, category=payload.category)
        return {"status": "saved", "record": record.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/memories/{doc_id}")
async def delete_long_term_memory(doc_id: str):
    memory = _require_memory_service()
    deleted = await memory.forget_memory(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Memory '{doc_id}' not found.")
    return {"status": "deleted", "doc_id": doc_id}


@router.get("/media/{conversation_id}/{filename}")
async def get_chat_media(conversation_id: str, filename: str):
    """Serves uploaded conversation media files from storage/media safely."""
    media_store = db_factory.get_media_store()
    try:
        path = media_store.resolve_media_path(conversation_id, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return FileResponse(path)
