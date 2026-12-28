<div align="center">

# 🧠 EUNICE — Sovereign Local-First AI Assistant

### _Your Private, Offline-First AI Workspace for Chat, Voice, Documents, and Guarded Automation._

[![Status](https://img.shields.io/badge/Status-Active_Development-22c55e?style=for-the-badge)](#)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white)](#)
[![React](https://img.shields.io/badge/React_18-TypeScript_%2B_Vite-61DAFB?style=flat-square&logo=react&logoColor=black)](#)
[![Ollama](https://img.shields.io/badge/Ollama-qwen3.5:4b-000000?style=flat-square&logo=ollama&logoColor=white)](#)

---

**EUNICE** runs local LLM chat, multimodal vision, persistent vector memory, offline voice (`Faster-Whisper` + `Kokoro-82M`), scanned-PDF OCR (`RapidOCR`), and permission-gated automation right on your own computer—while safely connecting to external MCP apps like **Gmail** and **Canva**.

> 📖 Full technical guide & codebase lives inside [`eunice/README.md`](./eunice/README.md).

</div>

---

## ⚡ Quick Start

```powershell
# 1. Pull local models
ollama pull qwen3.5:4b
ollama pull nomic-embed-text

# 2. Setup Python environment
cd eunice
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env

# 3. Start EUNICE (from repo root)
cd ..
python eunice\main.py
```

Open **http://127.0.0.1:8000** in your browser. See [`eunice/README.md`](./eunice/README.md) for architecture diagrams, offline voice/OCR setup, MCP configuration, and tests.
