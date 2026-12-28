# 🚀 API Module (Layer 2: Gateway & Streaming Bus)
**Role:** The web server gateway connecting the user interface to the core backend.

### Encapsulation Rules:
- FastAPI application hosting REST endpoints and Server-Sent Events (SSE) streaming.
- Routes: `/chat` (streaming conversation), `/tasks` (task progress & user approvals), `/models` (Ollama model list & switch).
- Isolates HTTP/network transport from core AI logic.
