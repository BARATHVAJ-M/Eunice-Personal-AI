from typing import AsyncGenerator
from core.database import create_conversation, save_message
from core.context_manager import build_context_for_llm
from core.llm_manager import generate_response_stream, generate_response

class ChatService:
    @staticmethod
    def initialize_conversation(conversation_id: int = None) -> int:
        if not conversation_id:
            return create_conversation()
        return conversation_id

    @staticmethod
    def save_user_message(conversation_id: int, message: str):
        save_message(conversation_id, "user", message)

    @staticmethod
    def get_context(conversation_id: int, message: str):
        return build_context_for_llm(conversation_id, message)

    @staticmethod
    async def process_stream(conversation_id: int, messages: list) -> AsyncGenerator[str, None]:
        full_response = []
        async for token in generate_response_stream(messages):
            full_response.append(token)
            yield token
        
        # Save assistant response after streaming completes
        final_text = "".join(full_response)
        save_message(conversation_id, "assistant", final_text)

    @staticmethod
    async def process_sync(conversation_id: int, messages: list) -> str:
        response_text = await generate_response(messages)
        save_message(conversation_id, "assistant", response_text)
        return response_text
