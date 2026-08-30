from typing import List, Dict, Any
from .database import get_conversation_history
from config import MAX_HISTORY_MESSAGES

SYSTEM_PROMPT = """You are Mini Eunice, a helpful and efficient AI assistant.
Keep your answers concise and direct. Do not hallucinate."""

def build_context_for_llm(conversation_id: int, new_message: str) -> List[Dict[str, str]]:
    """
    Builds the context for the LLM by combining:
    1. System Prompt
    2. Short-term Conversation History
    3. The new user message
    """
    
    messages = []
    
    # 1. Base System Prompt
    messages.append({"role": "system", "content": SYSTEM_PROMPT})
    
    # 2. Inject Short-term Conversation History
    # Fetch the configured number of recent messages from this conversation
    history = get_conversation_history(conversation_id, limit=MAX_HISTORY_MESSAGES)
    for msg in history:
        messages.append(msg)
        
    # 3. Add the new user message
    messages.append({"role": "user", "content": new_message})
    
    return messages

