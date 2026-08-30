import uvicorn
from starlette.applications import Starlette
from starlette.responses import StreamingResponse, JSONResponse
from starlette.routing import Route
import asyncio

from core.database import init_db, get_recent_conversations
from services.chat_service import ChatService

async def startup_event():
    init_db()

async def list_conversations(request):
    limit = int(request.query_params.get("limit", 5))
    return JSONResponse({"conversations": get_recent_conversations(limit)})

async def chat_endpoint(request):
    data = await request.json()
    message = data.get("message", "")
    conversation_id = data.get("conversation_id")
    stream = data.get("stream", False)

    # 1. Initialize or load conversation
    conv_id = ChatService.initialize_conversation(conversation_id)
        
    # 2. Save user message
    ChatService.save_user_message(conv_id, message)
    
    # 3. Build context
    messages = ChatService.get_context(conv_id, message)
    
    # 4. Generate Response
    if stream:
        return StreamingResponse(
            ChatService.process_stream(conv_id, messages), 
            media_type="text/event-stream",
            headers={"X-Conversation-ID": str(conv_id)}
        )
    else:
        response_text = await ChatService.process_sync(conv_id, messages)
        return JSONResponse({"response": response_text, "conversation_id": conv_id})

app = Starlette(
    debug=True,
    routes=[
        Route("/conversations", list_conversations, methods=["GET"]),
        Route("/chat", chat_endpoint, methods=["POST"]),
    ],
    on_startup=[startup_event]
)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)



