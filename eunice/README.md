<div align="center">

# 🧠 EUNICE — Sovereign Local-First AI Assistant

### _Your Private, Offline-First AI Workspace for Chat, Voice, Documents, and Guarded Automation._

[![Status](https://img.shields.io/badge/Status-Active_Development-22c55e?style=for-the-badge)](#)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white)](#)
[![React](https://img.shields.io/badge/React_18-TypeScript_%2B_Vite-61DAFB?style=flat-square&logo=react&logoColor=black)](#)
[![Ollama](https://img.shields.io/badge/Ollama-qwen3.5:4b-000000?style=flat-square&logo=ollama&logoColor=white)](#)
[![License](https://img.shields.io/badge/Offline--First-Local_Sovereignty-16a34a?style=flat-square)](#)

---

**EUNICE** (Edge-Native Unified Intelligent Cognitive Engine) is a **local-first Windows AI assistant** that runs models, memory, speech, OCR, and document search right on your own laptop—while connecting safely to apps like **Gmail**, **Canva**, **Windows Desktop**, and the **Web** behind a strict **Human Approval Shield**.

</div>

---

## 📋 Table of Contents

- [🎯 Why EUNICE?](#-why-eunice)
- [💡 How EUNICE Works (Simple Overview)](#-how-eunice-works-simple-overview)
- [🏗️ System Architecture](#️-system-architecture)
- [🔄 Safety-First Execution Workflow](#-safety-first-execution-workflow)
- [📊 Key Features](#-key-features)
- [📂 Project Structure](#-project-structure)
- [⚙️ Tech Stack](#️-tech-stack)
- [🚀 Getting Started](#-getting-started)
- [🔒 Offline vs. Online Breakdown](#-offline-vs-online-breakdown)
- [🧪 Running Tests](#-running-tests)
- [🗺️ Roadmap](#️-roadmap)

---

## 🎯 Why EUNICE?

Most AI assistants are cloud chatbots: your files, emails, and conversations leave your computer, they forget past context, and they either cannot touch your machine or do so without clear safety checks.

| Cloud Chatbots | EUNICE Local Workspace |
| :--- | :--- |
| 🔴 Sends your prompts & notes to cloud servers | 🟢 **Runs locally on your laptop** via Ollama (`qwen3.5:4b`) |
| 🔴 Loses context across sessions | 🟢 **SQLite + Vector Memory** (Facts, Skills & Saved Chats) |
| 🔴 Fails when offline | 🟢 **Core Chat, Voice, OCR, Vaults & OS Control work 100% offline** |
| 🔴 Unchecked tool execution | 🟢 **Human Approval Shield** (`SAFE` / `ELEVATED` / `CRITICAL`) + Kill Switch |

---

## 💡 How EUNICE Works (Simple Overview)

Think of EUNICE as **4 simple layers** working together on `http://127.0.0.1:8000`:

```text
┌──────────────────────┐     ┌──────────────────────┐     ┌──────────────────────┐
│  🖥️ React Web / App   │ ──▶ │  ⚡ FastAPI Kernel    │ ──▶ │  🧠 Ollama Local AI   │
│  Chat · Tasks · MCP  │     │  Router · Memory     │     │  qwen3.5:4b + Embeds │
│  Voice · Vaults      │ ◀── │  Safety Shield       │ ◀── │  Streaming Tokens    │
└──────────────────────┘     └──────────┬───────────┘     └──────────────────────┘
                                        │
                     ┌──────────────────┼──────────────────┐
                     ▼                  ▼                  ▼
             ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
             │  💻 OS & UI   │   │ 📚 Study RAG  │   │ 🔌 MCP Hub   │
             │ Files · Shell│   │ PDF · OCR    │   │ Gmail · Canva│
             └──────────────┘   └──────────────┘   └──────────────┘
```

1. **Auto / Chat / Task Routing:** Normal questions stay in fast **Chat** mode. Mentioning `"task"` (or switching to **Task** mode) wakes the step-by-step planner.
2. **Memory & Personality:** Your **Soul** settings (tone dials + user profile) and relevant saved memories are injected cleanly without bloating the prompt.
3. **Human Approval Shield:** Read-only steps (`SAFE`) run automatically. File edits, shell commands, web scraping, or external posts pause (`ELEVATED` / `CRITICAL`) until you click **Approve**.
4. **Offline Voice & OCR:** Speak locally via **Faster-Whisper**, hear warm neural female speech via **Kokoro-82M (`af_heart`)**, and read scanned PDFs or screenshots in `< 1s` via **RapidOCR**.

---

## 🏗️ System Architecture

```mermaid
graph TB
    subgraph "💻 Client Layer (React + TypeScript)"
        UI["🌐 Lightweight Dark UI<br/>Chat · Tasks · Memories · Vaults · MCP Hub"]
        VOICE_UI["🎙️ Mic Loop & Sentence Prefetch Audio"]
    end

    subgraph "⚡ FastAPI Server & Bootstrap (Port 8000)"
        API["🔧 REST + SSE + WebSocket Gateway"]
        LIFE["🔄 SystemLifecycle & SchedulerWorker"]
    end

    subgraph "🧠 Core Cognitive Kernel"
        CHAT["💬 ChatService"]
        PLAN["📋 GoalPlanner & TrafficCopRouter"]
        ORCH["🛡️ CognitiveOrchestrator & ApprovalGate"]
        MEM["🧠 UnifiedMemoryService & SoulService"]
        DOC["📚 StudyVaultService (Two-Tier RAG + OCR)"]
        TTS_STT["🔊 OfflineVoiceEngine (Whisper + Kokoro-82M)"]
    end

    subgraph "🔌 Execution & Connectors"
        OS["💻 OS & Filesystem (psutil, Shell, OCR)"]
        DSK["🖱️ Desktop UIA (Windows Apps)"]
        WEB["🌐 Web Search, Scraper & Playwright"]
        MCP["🔗 MCP Connectors (Gmail MCP, Canva MCP)"]
    end

    subgraph "🗄️ Local Storage & Models"
        DB["🗃️ SQLite WAL + FTS5 + Vector BLOBs"]
        OLL["🦙 Ollama (127.0.0.1:11434)"]
    end

    UI <-->|REST / SSE| API
    VOICE_UI <-->|WebSocket PCM16 / WAV| API
    API --> CHAT
    API --> LIFE
    CHAT --> MEM
    CHAT --> PLAN
    PLAN --> ORCH
    ORCH --> OS & DSK & WEB & MCP
    DOC <--> DB
    MEM <--> DB
    CHAT <--> OLL
    PLAN <--> OLL
    API --> TTS_STT
```

---

## 🔄 Safety-First Execution Workflow

```mermaid
flowchart TD
    A["🗣️ User Input (Text, Voice, or Image)"] --> B{"🧭 Chat or Task Mode?"}
    B -->|Chat / Vision| C["👁️ Fast OCR Assist + Local Memory"]
    C --> D["💬 Stream Reply from Ollama"]
    B -->|Task Mode| E["📋 Plan Minimal JSON Steps"]
    E --> F{"🛡️ Check Step Risk Tier"}
    F -->|SAFE| G["⚡ Execute Immediately"]
    F -->|ELEVATED or CRITICAL| H["✋ Pause & Show Approval Shield"]
    H -->|Approved| G
    H -->|Denied / Stop Task| I["🛑 Cancel Cleanly & Log Audit"]
    G --> J["📝 Synthesize Clean Summary"]
    J --> K["🔊 Optional Kokoro Voice Readout"]
```

---

## 📊 Key Features

- **💬 Fast Streaming Chat & Multimodal Vision:** Streams responses live with code blocks, image attachment support (`768px` auto-resize), and copy actions.
- **🎙️ 100% Offline Voice Loop:**
  - **Speech-to-Text (STT):** `faster-whisper` (`tiny.en`) with cached-first `local_files_only=True` loading and live WebSocket streaming.
  - **Text-to-Speech (TTS):** Neural **Kokoro-82M** (`af_heart` default, configurable in `settings.yaml` / `.env`) with sentence-ahead prefetching and automatic Windows SAPI fallback.
- **👁️ Fast Offline OCR (`RapidOCR`):** Extracts text from screenshots and scanned PDFs locally in under 1 second via `onnxruntime`, plus direct `os.ocr_image` tool support.
- **📚 Permission-Gated Study Vaults (Two-Tier RAG):** Approve specific study folders (`.pdf`, `.md`, `.txt`), index pages & scanned PDFs incrementally by SHA-256, generate file summaries, and ask cited questions without leaking general memory.
- **🧠 Persistent Long-Term Memory & Soul:** Save **Facts**, **Skills**, or **entire conversations** (`Save to Long Memory`) with semantic + keyword recall, and tune EUNICE's personality dials (`Humor`, `Honesty`, `Bluntness`, `Proactivity`) and user profile.
- **🔌 Unified 1-Click MCP Hub:** Manage **Canva MCP** (OAuth2 PKCE) and **External Gmail MCP** (`@gongrzhe/server-gmail-autoauth-mcp`) from one clean **MCP Tools** screen—with tool inspection and 1-click connect/disconnect.
- **🛡️ Safety Shield & Scheduled / Continuous Tasks:** Every action is risk-graded (`SAFE` / `ELEVATED` / `CRITICAL`), audit-logged in SQLite, cancellable at any moment (**Stop Task**), and supports scheduled jobs and observe-diff-act loops.

---

## 📂 Project Structure

```text
eunice/
├── main.py                      # Master FastAPI + Uvicorn server runner (127.0.0.1:8000)
├── desktop_app.py               # Optional native window launcher (pywebview / Edge app mode)
├── pyproject.toml               # Python project metadata & optional voice/desktop extras
├── requirements.txt             # Runtime Python dependencies
├── .env.example                 # Safe template for secrets & environment overrides
│
├── core/                        # Business logic & cognitive engines
│   ├── chat/                    # ChatService (streaming, vision + OCR assist, auto-titling)
│   ├── documents/               # Study Vault extractor, RapidOCR engine, chunker, retriever
│   ├── memory/                  # Short-term TTL + Long-term vector/FTS memory + policy guards
│   ├── planning/                # GoalPlanner, GoalDecomposer, DependencyGraph, ParamResolver
│   ├── safety/                  # RiskEvaluator, PolicyEngine, ApprovalGate, Scoped Leases
│   ├── scheduler/               # Background SchedulerWorker & SchedulerService
│   ├── soul/                    # Personality dials, identity Markdown & user profile compiler
│   ├── tasks/                   # TaskRunner, ContinuousTaskController & ResponseSynthesizer
│   └── voice/                   # OfflineVoiceEngine (Faster-Whisper STT + Kokoro-82M / SAPI TTS)
│
├── driver/                      # Execution driver & capability contract menu
├── execution/                   # Pluggable tool & MCP connectors
│   ├── core/                    # DeclarativeConnector & ConnectorRegistry loader
│   ├── mcp/                     # Canva MCP (remote OAuth PKCE) & Gmail MCP (stdio)
│   └── modules/                 # OS/Filesystem/OCR, Windows Desktop UIA & Web/Playwright
│
├── foundation/                  # Config manager, lifecycle bootstrap, logging & FastAPI routers
├── models/                      # OllamaClient, TrafficCopRouter & PromptBuilder
├── storage/                     # SQLite WAL / Vector / Media stores & Postgres compatibility driver
├── frontend/                    # React 18 + TypeScript + Vite source code
├── ui-dist/                     # Pre-built production frontend bundle served by FastAPI
├── docs/                        # Architecture notes & setup documentation
└── tests/                       # Automated pytest suite (200+ tests)
```

---

## ⚙️ Tech Stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Frontend UI** | React 18, TypeScript, Vite, Plain CSS | Lightweight dark workspace UI (zero heavy animations/blur) |
| **Backend API** | FastAPI, Uvicorn, Pydantic v2 | Async REST, SSE token/event streaming & Voice WebSocket |
| **Local LLM & Embeddings** | Ollama (`qwen3.5:4b`, `nomic-embed-text`) | Local chat, vision, JSON planning & embeddings |
| **Voice (STT + TTS)** | `faster-whisper`, `kokoro-onnx` (`af_heart`), SAPI | 100% offline speech recognition & natural female voice |
| **Document RAG & OCR** | `pypdf`, `rapidocr-onnxruntime`, Pillow | Digital PDF, scanned-PDF & image text extraction |
| **Storage** | SQLite (WAL + FTS5 + BLOB vectors), PostgreSQL driver | Local conversations, memories, vaults, tasks & audit logs |
| **Automation & MCP** | `psutil`, `uiautomation`, `playwright`, `mcp` | Windows control, web search/browser & external MCP apps |

---

## 🚀 Getting Started

### Prerequisites
- **Windows 10 / 11** (64-bit)
- **Python 3.11+** (3.12 recommended)
- **Ollama** installed and running ([ollama.com](https://ollama.com))
- *(Optional)* **Node.js 18+** if you want to edit the React frontend or run External Gmail MCP (`npx`)

### 1. Pull Required Local Ollama Models
```powershell
ollama pull qwen3.5:4b
ollama pull nomic-embed-text
```

### 2. Install Python Environment
```powershell
cd eunice
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Optional: Offline voice STT + Kokoro TTS
pip install faster-whisper "av>=11,<17" kokoro-onnx soundfile
```

### 3. Configure `.env` (Keep Private — Never Commit)
```powershell
Copy-Item .env.example .env
```
Edit `.env` only if you want to override Ollama URL, Kokoro voice (`EUNICE_TTS_VOICE=af_heart`), or add optional **Canva MCP** (`CANVA_CLIENT_ID`, `CANVA_CLIENT_SECRET`) / **Gmail MCP** credentials (`storage/secrets/gmail_credentials.json`).

### 4. *(Optional)* Download Kokoro-82M Voice Models for Offline Female Speech
Download `kokoro-v1.0.onnx` and `voices-v1.0.bin` into `eunice/storage/models/kokoro/`:
```powershell
New-Item -ItemType Directory -Force storage\models\kokoro | Out-Null
curl.exe -L -o storage\models\kokoro\kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl.exe -L -o storage\models\kokoro\voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```
*(If omitted, EUNICE automatically falls back to built-in Windows SAPI speech.)*

### 5. Run EUNICE
```powershell
# From the repository root (containing the eunice/ folder):
python eunice\main.py
```
Then open **http://127.0.0.1:8000** in your browser (or run `python eunice\desktop_app.py` for standalone desktop window mode).

*(If you edit `eunice/frontend/src/`, rebuild the static UI with `cd eunice\frontend && npm install && npm run build`.)*

---

## 🔒 Offline vs. Online Breakdown

- **100% Offline (Localhost only):** Chat, Vision, Memories, Study Vaults, RapidOCR, Kokoro-82M TTS, Whisper STT (once cached), Soul/Personality, SQLite/Vector search, OS & Desktop control, Task Scheduler, and the React UI (zero external font/script CDNs).
- **Requires Internet Only When Invoked:**
  - `web.search` (DuckDuckGo Lite), `web.scrape_url`, and `web.browse_*` (Playwright)
  - **Gmail MCP** (Google OAuth + Gmail API)
  - **Canva MCP** (Canva OAuth2 PKCE + `api.canva.com`)

---

## 🧪 Running Tests

```powershell
# From the repository root:
.\eunice\.venv\Scripts\python.exe -m pytest eunice\tests -k "not live_ollama" -q
```

---

## 🗺️ Roadmap

- [x] Core FastAPI + Ollama + SQLite WAL + Vector Memory kernel
- [x] Guarded multi-step Task Planner, Approval Shield & Kill Switch
- [x] Lightweight React + TypeScript + Vite workspace UI
- [x] Permission-gated Study Vault RAG + Offline RapidOCR (`pypdf` + `onnxruntime`)
- [x] Offline Voice Loop (`faster-whisper` STT + `Kokoro-82M` `af_heart` TTS)
- [x] Unified MCP Hub (`Canva MCP` + `External Gmail MCP`)
- [ ] Common background watcher & plug-and-play app connectors (Telegram, Office `.pptx`)

---

<div align="center">

### ⭐ Built for Private, Fast, Human-Controlled Local AI.

</div>
