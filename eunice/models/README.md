# 🤖 Models Module (Layer 4: Local Model Engine)
**Role:** Manages local LLM inference via Ollama and power-efficient memory handling.

### Encapsulation Rules:
- Directly communicates with the local Ollama server (http://127.0.0.1:11434).
- Auto-detects installed models (`ollama list`).
- Implements the "Think & Flush" lifecycle (unloading models from VRAM with `keep_alive=0` when idle).
- Exposes a clean, simple `generate()` and `stream_chat()` interface to the rest of the app.
- Changes to Ollama API or switching to llama.cpp will ONLY touch this folder.
