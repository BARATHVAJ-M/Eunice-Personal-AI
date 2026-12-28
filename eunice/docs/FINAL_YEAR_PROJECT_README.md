<div align="center">

# 🧠 EUNICE OS — Distributed Personal AI Assistant

### _100% Local. 150 Specialized Agents. Synchronized Infinite Memory._

</div>

---

## 📋 Table of Contents
- [🎯 Problem Statement](#-problem-statement)
- [💡 Our Solution](#-our-solution)
- [🏗️ System Architecture](#️-system-architecture)
- [🔄 Core Workflows](#-core-workflows)
- [🧠 The 150-Agent Architecture](#-the-150-agent-architecture)
- [⚙️ Tech Stack (Conceptual)](#️-tech-stack-conceptual)

---

## 🎯 Problem Statement

Current cloud-based virtual assistants (like Siri, Alexa, or ChatGPT) suffer from fundamental architectural flaws:
1. **Privacy & Data Sovereignty:** They send all personal data, screen context, and private files to remote cloud servers for processing.
2. **Single-Model Bottleneck:** They attempt to solve every problem using a single massive neural network, which leads to hallucinations and poor performance on complex, multi-step workflows.
3. **Fragmented Context:** Your PC does not know what you did on your laptop, and your laptop doesn't know what you did on your PC.
4. **Internet Dependency:** They completely fail offline or on low-bandwidth networks.

---

## 💡 Our Solution

**Eunice OS** completely decentralizes personal AI, bringing it directly to the edge (your personal devices). 

Instead of a single cloud brain, Eunice acts as a **Local-First, Sync-Later Distributed OS**. It runs a complete suite of AI tools natively on your Laptop, and a parallel suite natively on your Mobile laptop. When you are offline, both operate independently at lightning speed. When connected to the internet, they silently synchronize their memory.

### ✅ Key Innovations
| Traditional Cloud AI | Eunice OS (Our Project) |
|---|---|
| 🔴 Processes data on company servers | 🟢 **100% Local Processing** on Laptop/Mobile hardware |
| 🔴 Uses one general-purpose LLM | 🟢 Uses an **Intent Router** to trigger **150 Specialized Agents** |
| 🔴 Useless without internet | 🟢 **Fully offline** execution capabilities |
| 🔴 Forgets context across devices | 🟢 **P2P Memory Sync** — Laptop and Mobile share a unified brain |

---

## 🏗️ System Architecture

Eunice completely removes the need for physical console bridges or cables. Every device is an independent "Node".

```mermaid
graph TB
    subgraph "💻 Node 1: Laptop Native (Windows)"
        L_UI["Desktop Interface"]
        L_ROUT["🧠 Local Intent Router"]
        L_LLM["🦙 Local LLM Engine (Ollama)"]
        L_DB["🗃️ Local Vector Memory (SQLite)"]
        L_AGENTS["🛠️ 150 Desktop Agents<br>(Coding, OS Control, Browser)"]
        
        L_UI --> L_ROUT
        L_ROUT <--> L_LLM
        L_ROUT <--> L_DB
        L_ROUT <--> L_AGENTS
    end

    subgraph "☁️ The Sync Layer (Internet)"
        SYNC["🔄 Encrypted Database Sync Engine<br>(P2P / Cloud Relay)"]
    end

    subgraph "📱 Node 2: Mobile Native (Windows)"
        M_UI["Mobile Interface"]
        M_ROUT["🧠 Local Intent Router"]
        M_LLM["🦙 Local LLM Engine (On-Device)"]
        M_DB["🗃️ Local Vector Memory (SQLite)"]
        M_AGENTS["🛠️ Mobile Agents<br>(Calls, SMS, Location)"]

        M_UI --> M_ROUT
        M_ROUT <--> M_LLM
        M_ROUT <--> M_DB
        M_ROUT <--> M_AGENTS
    end

    L_DB <.->|Background Sync when Online| SYNC
    M_DB <.->|Background Sync when Online| SYNC

    style L_UI fill:#2196F3,color:#fff
    style M_UI fill:#4CAF50,color:#fff
    style SYNC fill:#FF9800,color:#fff
    style L_DB fill:#9C27B0,color:#fff
    style M_DB fill:#9C27B0,color:#fff
```

### The "Local-First, Sync-Later" Philosophy
1. **Independent Execution:** Your laptop runs its own local LLM and orchestrates its own desktop agents (like the Coding Agent or Web Researcher).
2. **Device-Specific Agents:** The Laptop has agents designed for PC workflows (Command Prompt, File System, VS Code). The Mobile device has agents designed for mobile workflows (GPS, SMS, Calls).
3. **Unified Memory:** While the actions are separate, the *Memory* is shared. If you tell Eunice on your laptop, *"Remind me to finish the financial report when I open my laptop,"* that context is saved to the mobile SQLite database. The moment internet is accessed, the databases sync. When you open your laptop, the Laptop Eunice knows exactly what to do.

---

## 🔄 Core Workflows

### 1. The Execution Workflow (Laptop)
```mermaid
flowchart LR
    A["👤 User types prompt<br>on Laptop"] --> B["🧠 Intent Router"]
    B --> C{"🔍 Selects appropriate<br>Agent (1 of 150)"}
    C --> D["👨‍💻 Coding Agent"]
    C --> E["🔬 Web Research Agent"]
    C --> F["📅 Productivity Agent"]
    D --> G["⚙️ Uses Laptop Tools<br>(CMD, Browser, Files)"]
```

### 2. The Synchronization Workflow
```mermaid
flowchart TD
    A["Laptop writes new context<br>to Local DB (Offline)"] --> B{"🌐 Internet<br>Detected?"}
    B -->|Yes| C["🔄 Push changes to<br>Sync Relay"]
    C --> D["📱 Mobile pulls changes<br>to Mobile DB"]
    B -->|No| E["⏳ Wait in Queue"]
```

---

## 🧠 The 150-Agent Architecture

Eunice does not rely on one prompt to do everything. It maps user intents to specific agents.

| Category | Laptop Agents | Mobile Agents | Shared Capability |
|----------|---------------|---------------|-------------------|
| **Software Dev** | Coding Agent, Git Agent, Debugging Agent | None (PC only) | Code explanation available via memory. |
| **System Ops** | File System Agent, App Launcher, CMD Agent | Notification Triage, Battery Agent | Full device automation. |
| **Research** | Playwright Web Scraper, Data Extractor | Basic Web Search | Output is synced to both databases. |
| **Memory** | Long-Term Memory, Context Retriever | Long-Term Memory, Context Retriever | The databases are identical post-sync. |

---

## ⚙️ Tech Stack (Conceptual Blueprint)

To bring this architecture to life, the following conceptual tech stack is utilized:

1. **AI Inference Layer:**
   - **Laptop:** Local LLMs (e.g., Llama 3 / Qwen) running via Ollama.
   - **Mobile:** On-device quantized models (e.g., MediaPipe / MLC LLM).
2. **Orchestration Layer:**
   - **Laptop:** Python-based multi-agent framework.
   - **Mobile:** Kotlin-based multi-agent framework.
3. **Database Layer:**
   - Local SQLite with Vector Extensions for RAG on both devices.
4. **Sync Layer:**
   - E2E Encrypted peer-to-peer sync (or lightweight Firebase/Supabase relay) that specifically merges SQLite vector embeddings in the background.
