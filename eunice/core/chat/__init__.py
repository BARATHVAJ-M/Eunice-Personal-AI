"""Dedicated Chat & Conversation Service Module."""
from .contracts import IChatService
from .service import ChatService

__all__ = ["IChatService", "ChatService"]
