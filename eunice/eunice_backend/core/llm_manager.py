import httpx
from typing import List, Dict, Any, AsyncGenerator

from config import OLLAMA_URL, DEFAULT_MODEL

async def generate_response_stream(messages: List[Dict[str, str]]) -> AsyncGenerator[str, None]:
    """
    Sends the formatted messages to Ollama and streams the response back.
    """
    payload = {
        "model": DEFAULT_MODEL,
        "messages": messages,
        "stream": True,
        "keep_alive": "2m"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            async with client.stream("POST", f"{OLLAMA_URL}/api/chat", json=payload, timeout=60.0) as response:
                if response.status_code != 200:
                    text = await response.aread()
                    yield f"[Ollama Error {response.status_code}: {text.decode()}]"
                    return
                
                async for chunk in response.aiter_lines():
                    if chunk:
                        import json
                        try:
                            data = json.loads(chunk)
                            if "message" in data and "content" in data["message"]:
                                yield data["message"]["content"]
                        except json.JSONDecodeError:
                            continue
    except Exception as e:
        yield f"[Error communicating with Ollama: {str(e)}]"

async def generate_response(messages: List[Dict[str, str]]) -> str:
    """
    Sends the formatted messages to Ollama and returns the full response.
    """
    payload = {
        "model": DEFAULT_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": "2m"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=60.0)
            response.raise_for_status()
            data = response.json()
            return data["message"]["content"]
    except Exception as e:
        return f"[Error communicating with Ollama: {str(e)}]"
