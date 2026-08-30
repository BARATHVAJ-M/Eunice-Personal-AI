<div align="center">

# 🧠 Eunice — The Future of Autonomous Personal AI

### _Total Privacy. Zero Latency. 150 Specialized Agents in Your Pocket._

[![Status](https://img.shields.io/badge/Status-In_Development-blue?style=for-the-badge)](#)
[![Python](https://img.shields.io/badge/Python-3.14-3776AB?style=flat-square&logo=python&logoColor=white)](#)
[![Android](https://img.shields.io/badge/Android-Termux-3DDC84?style=flat-square&logo=android&logoColor=white)](#)
[![Ollama](https://img.shields.io/badge/Ollama-Qwen2.5:1.5B-000000?style=flat-square&logo=ollama&logoColor=white)](#)
[![Starlette](https://img.shields.io/badge/Starlette-API-FF4B4B?style=flat-square&logo=fastapi&logoColor=white)](#)

---

**Eunice** is a revolutionary operating-system-level personal assistant powered by **150 specialized autonomous agents**. Running entirely locally via an embedded LLM on Android (Termux), Eunice provides day-to-day task automation, semantic memory, and context-aware reasoning—**without relying on the cloud**. 

</div>

---

## 📋 Table of Contents

- [🎯 The Problem We Solve](#-the-problem-we-solve)
- [💡 The Eunice Solution](#-the-eunice-solution)
- [🏗️ System Architecture](#️-system-architecture)
- [🔄 Agent Workflow](#-agent-workflow)
- [📂 Project Structure](#-project-structure)
- [⚙️ Tech Stack](#️-tech-stack)
- [🚀 Getting Started](#-getting-started)
- [🔒 Privacy & Sovereignty](#-privacy--sovereignty)
- [📊 Key Features](#-key-features)
- [🗺️ Roadmap](#️-roadmap)

---

## 🎯 The Problem We Solve

> ### 🚨 The Current State of AI
> Current AI assistants (Siri, Google Assistant, ChatGPT) suffer from critical real-world flaws:
>
> - 📍 **Zero Privacy:** All your highly personal data, conversations, and habits are sent to corporate servers.
> - 🌐 **Internet Dependency:** They fail completely in low-connectivity areas, making offline automation impossible.
> - 🧠 **Amnesia:** They lack persistent, structured memory and cannot recall context across long timelines.
> - ⚙️ **Limited Capability:** They are single-threaded text generators, not autonomous agents capable of performing complex multi-step digital chores.
>
> **The Real-World Need:** A completely local, private, and highly capable assistant that actually *does* the work for you on your device.

---

## 💡 The Eunice Solution

**Eunice** shifts the paradigm from "Cloud-based Chatbot" to "Local Autonomous Agent Ecosystem."

```text
┌─────────────────┐         ┌──────────────────┐         ┌─────────────┐
│ 🗣️ USER INTENT  │ ──────▶ │ 🧠 EUNICE ROUTER │ ──────▶ │ 🤖 150 AGENTS│
│ Natural Speech  │         │   Semantic RAG   │         │ Task Execute│
│  or Text Input  │         │  Memory Lookup   │         │ Action Take │
└─────────────────┘         └──────────────────┘         └─────────────┘
```

### ✅ Why Eunice is the Future

| Current Cloud Assistants | Eunice OS |
|---|---|
| 🔴 Processes data on remote servers | 🟢 **100% Local processing** on your device |
| 🔴 Single conversational model | 🟢 **150 Specialized Agents** for precise tasks |
| 🔴 No long-term memory | 🟢 **Vector RAG & SQLite DB** for perfect recall |
| 🔴 Needs high-speed internet | 🟢 **Works entirely offline** (Local Qwen2.5 LLM) |

---

## 🏗️ System Architecture

```mermaid
graph TB
    subgraph "💻 Client / UI Layer"
        PC["🖥️ PC Console<br/><i>Python CLI</i>"]
        MB["📱 Mobile UI<br/><i>(Coming Soon)</i>"]
    end

    subgraph "⚡ Eunice Core (Android Termux)"
        API["🔧 Starlette REST API<br/>Port 8000"]
        ROUT["🧠 Agent Router<br/>(150+ Specialized Agents)"]
    end

    subgraph "🤖 Local LLM Engine"
        OLL["🦙 Ollama Server<br/>Port 11434"]
        MDL["🧠 Qwen2.5:1.5b Model"]
    end

    subgraph "🗄️ Memory & RAG"
        DB["🗃️ SQLite Database<br/>eunice.db"]
    end

    PC -->|HTTP via ADB| API
    MB -->|Internal API| API
    
    API --> ROUT
    ROUT <--> DB
    ROUT <--> OLL
    OLL --> MDL

    style PC fill:#4CAF50,stroke:#2E7D32,color:#fff
    style API fill:#FF9800,stroke:#E65100,color:#fff
    style OLL fill:#9C27B0,stroke:#6A1B9A,color:#fff
    style DB fill:#47A248,stroke:#2E7D32,color:#fff
    style ROUT fill:#2196F3,stroke:#1565C0,color:#fff
```

---

## 🔄 Agent Workflow

```mermaid
flowchart TD
    A["🗣️ User Inputs Request"] --> B["🧠 Intent Recognition Engine"]
    B --> C{"🔍 Does it require<br/>past context?"}
    C -->|Yes| D["📚 Retrieve from Memory DB (RAG)"]
    C -->|No| E["⚡ Route to Specific Agent"]
    D --> E
    E --> F["🤖 Agent Formulates Plan"]
    F --> G{"🔒 Requires User<br/>Permission?"}
    G -->|Yes| H["✋ Ask for Confirmation"]
    H -->|Approved ✅| I["✅ Execute Action<br/>(e.g., Send Email, Set Alarm)"]
    G -->|No| I
    I --> J["📝 Save Event to Memory"]
    J --> K["💬 Return Response to User"]

    style A fill:#4CAF50,color:#fff
    style E fill:#2196F3,color:#fff
    style D fill:#795548,color:#fff
    style I fill:#E91E63,color:#fff
    style K fill:#4CAF50,color:#fff
```

---

## 📂 Project Structure

```text
FALLEN ANGEL/
├── 🧠 eunice/                # The Core AI Codebase
│   ├── eunice_backend/       # Android Termux API (Starlette + DB + LLM Logic)
│   └── eunice_client/        # PC Command Line Interface
│
├── 📚 docs/                  # System Blueprints & Agent Designs
│   └── engines/              # Design specs for all 150 autonomous agents
│
└── 📄 README.md              # You are here!
```

> 📖 **Each folder has its own detailed README** → [`docs/README.md`](./docs/README.md) · [`eunice/README.md`](./eunice/README.md) · [`eunice/eunice_backend/README.md`](./eunice/eunice_backend/README.md) · [`eunice/eunice_client/README.md`](./eunice/eunice_client/README.md)

---

## ⚙️ Tech Stack

<table>
<tr>
<th width="200">Layer</th>
<th>Technology</th>
<th>Purpose</th>
</tr>
<tr>
<td><b>🤖 Intelligence</b></td>
<td>
  <img src="https://img.shields.io/badge/Ollama-black?logo=ollama&logoColor=white" />
  <img src="https://img.shields.io/badge/Qwen2.5:1.5b-blue?logo=alibabacloud&logoColor=white" />
</td>
<td>Local on-device reasoning and natural language processing.</td>
</tr>
<tr>
<td><b>⚡ Core Backend</b></td>
<td>
  <img src="https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Starlette-red" />
</td>
<td>High-performance, lightweight API running on Android Termux.</td>
</tr>
<tr>
<td><b>🗄️ Memory</b></td>
<td>
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" />
</td>
<td>Persistent local memory, context storage, and conversation history.</td>
</tr>
<tr>
<td><b>📱 Environment</b></td>
<td>
  <img src="https://img.shields.io/badge/Android-Termux-3DDC84?logo=android&logoColor=white" />
</td>
<td>Executing a full Linux environment natively on mobile devices.</td>
</tr>
</table>

---

## 🚀 Getting Started

Eunice is currently designed to run its core backend on an Android phone (via Termux) while being controlled by a PC via USB.

### Prerequisites
- **Android Phone:** with Termux and Ollama installed.
- **PC:** with Python 3 installed.
- **ADB:** Android Debug Bridge installed on PC.

### Installation

**1. On your Phone (Termux):**
```bash
ollama run qwen2.5:1.5b
cd ~/eunice_backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

**2. On your PC (Terminal):**
```bash
# Setup port forwarding
adb reverse tcp:8000 tcp:8000

# Start the client
cd "FALLEN ANGEL\eunice\eunice_client"
python cmd_interface.py
```

---

## 🔒 Privacy & Sovereignty

Eunice is built on the philosophy of **Absolute Data Sovereignty**.
- **No Cloud APIs:** Your voice, texts, and habits never leave the physical boundaries of your phone.
- **Air-Gapped Ready:** Eunice's core logic works perfectly without Wi-Fi or cellular data.

---

## 📊 Key Features

- ✅ **Local LLM Engine:** Qwen2.5 integrated via Ollama natively on Android.
- ✅ **Infinite Memory:** SQLite-backed context manager ensuring Eunice remembers everything.
- ✅ **Modular Architecture:** Designed to scale to 150+ distinct, specialized agent tools.
- ✅ **Lightning Fast:** Thin Starlette API wrapper ensures zero bloat.
- ✅ **Cross-Device Control:** Control your phone's AI via PC command line over ADB.

---

## 🗺️ Roadmap

- [x] Phase 1: Local LLM setup on Android Termux
- [x] Phase 2: Memory & Context DB implementation
- [x] Phase 3: PC-to-Phone ADB communication link
- [ ] Phase 4: Implement first 5 core agents (Browser, Map, Math, Clock, Weather)
- [ ] Phase 5: Build native Android UI App for direct phone interaction
- [ ] Phase 6: Expand to 150+ specialized agent ecosystem

---

<div align="center">

### ⭐ Welcome to the Future of Personal AI.

</div>
