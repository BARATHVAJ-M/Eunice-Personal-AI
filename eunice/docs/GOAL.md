# 🎯 EUNICE: Sovereign Edge-Native AI Operating System

> **Personal AI Operating Kernel for Consumer Laptops**  
> *Private, local-first, permission-gated, and model-agnostic intelligence that actually completes real work across your laptop.*

---

## 📌 1. Project Details (What EUNICE Is)

**EUNICE** is a **local-first Personal AI Operating System** built for everyday Windows laptops. Instead of trapping the user inside a cloud chatbot or forcing them to juggle five disconnected AI apps, EUNICE puts **one unified, private assistant** directly on the user's machine.

* **100% Local & Private by Default:** Runs open-source language models locally via Ollama (`llama3.2:3b`, `qwen2.5:7b`, `deepseek-r1`, etc.) with zero cloud telemetry.
* **Sovereign Memory & Identity:** Your identity, TARS-style personality dials, and saved long-term knowledge stay in your own local files and SQLite/Vector vault—never locked inside a vendor's cloud.
* **Real Execution Without Fear:** Connects to laptop apps and OS tools (`filesystem`, `system`, `web`, `gmail`, terminal, MCP) through typed contracts, human-in-the-loop approval gates, and deterministic execution.

---

## 💥 2. Complete Problems List (Why Existing AI Systems Fail)

Before designing EUNICE, we identified **every major real-world problem** across Big Tech OS assistants, cloud subscriptions, and early open-source AI agents:

### A. Big Tech & Cloud Vendor Problems
1. **Privacy & Surveillance Backlash:** Features like continuous desktop screen capture (e.g., Microsoft Recall) take periodic screenshots of everything you do, creating severe security and privacy risks.
2. **Hardware Gatekeeping & Planned Obsolescence:** Major OS AI suites demand expensive \$1,200+ NPU laptops ("Copilot+ PCs") or latest-gen hardware, leaving students and everyday 8GB/16GB laptops behind.
3. **Subscription Traps & Offline Failure:** Cloud assistants cost ~\$20/month per vendor. If you stop paying—or lose internet on a train or flight—your assistant stops working.
4. **Walled Gardens & Vendor Lock-In:** Big Tech locks you to their own models (OpenAI, Gemini, or Apple). You cannot freely swap in newer, better open-source models.

### B. Daily User Workflow Problems
5. **Fragmented Multi-App Copy-Paste Hell:** Users today jump between Claude for coding, Gemini for research, and ChatGPT for writing—constantly taking screenshots and copy-pasting prompts between disconnected tabs that have zero awareness of what is on your laptop.
6. **Memory Amnesia & Model Lock-In:** Switching AI providers wipes out your context, habits, and project knowledge. Worse, cloud companies decide what to remember about you without giving you true ownership.

### C. Technical & Safety Problems in Existing AI Agents
7. **Unchecked "God Mode" Agent Risk (Security Crisis):** Recent viral open-source agents proved that giving an AI unrestricted shell/skill access leads to credential theft (`.env` / API key leaks), remote code execution flaws, and accidental file destruction.
8. **Silent Memory Bloat & False Auto-Saving:** Naive memory systems auto-save casual chat noise into vector databases, causing stale/conflicting facts to pollute small models over time.
9. **Battery & Thermal Drain:** Keeping multi-gigabyte models pinned in GPU/VRAM 24/7 overheats laptops, drains batteries in ~2 hours, and spins fans loudly.
10. **Fragile "Pixel-Clicking" Automation:** Vision-based UI agents take screenshots and guess mouse coordinates—slow, expensive, and broken whenever a window moves or a popup appears.

---

## ✅ 3. How EUNICE Solves Every Problem

| # | Problem | EUNICE Solution |
| :--- | :--- | :--- |
| **1** | **Screen Surveillance Risk** | **Zero Screen Snooping:** EUNICE never captures background screenshots of your desktop. It interacts deterministically through explicit APIs, OS tools, and user-approved actions. |
| **2** | **Expensive Hardware Gatekeeping** | **Runs on Standard Laptops:** Engineered for normal 8GB/16GB RAM laptops using quantized 3B/7B models—no dedicated \$1,200+ NPU required. |
| **3** | **Subscriptions & Offline Lockout** | **100% Free & Offline-First:** Core chat, planning, memory, and local file/system tasks work completely offline via Ollama. |
| **4** | **Vendor & Model Lock-In** | **Universal Model Democracy:** Swap between Llama, Qwen, DeepSeek, Mistral, or Gemma in one click without losing your chats, soul, or memory. |
| **5** | **Fragmented Multi-App Switching** | **One Unified Workspace + App Contracts:** One central chat controls Gmail, Filesystem, System Telemetry, Web Search, and future MCP apps from one place. |
| **6** | **Memory Amnesia** | **Sovereign Unified Memory:** Decouples memory from the AI model so your facts, habits, and saved chats stay yours permanently on disk. |
| **7** | **"God Mode" Security & Secret Leaks** | **The Shield (Zero-Trust Gates):** Every action has a strict Risk Tier (`SAFE`, `ELEVATED`, `CRITICAL`), `PathGuard` blocks OS roots and `.env`/OAuth secrets, `SecretMaskingFormatter` redacts logs, and destructive steps freeze for human approval. |
| **8** | **Memory Bloat & False Saves** | **30-Day Rolling TTL + User-Only Long-Term Save:** Normal chats auto-expire after 30 days of inactivity; **nothing** enters Long-Term Memory unless the user explicitly saves it. |
| **9** | **Battery & Thermal Drain** | **Ephemeral "Think & Flush":** Loads the model briefly to think/plan, then unloads VRAM (`keep_alive=0s`) while deterministic Python/OS code executes the steps. |
| **10** | **Fragile Pixel Clicking** | **Contract-Driven API/CLI Execution:** Uses typed Pydantic contracts, PowerShell/CLI, Google APIs, and MCP—100x faster and independent of screen layout. |

---

## 🚀 4. Core Innovations & Extra Features

### 💡 Innovation 1: Ephemeral "Think & Flush" (Eco-Inference)
* Keeps interactive chat responsive while unloading heavy planning models (`keep_alive=0s`) as soon as a multi-step plan is handed off to deterministic execution—cutting thermal and battery overhead dramatically.

### 💡 Innovation 2: Zero-Trust Permission Shield + Diff & Undo
* **Strictest-of Risk Grading:** Combines pattern-based `RiskEvaluator` with each connector's declared `RiskLevel`.
* **Human-in-the-Loop Gate:** `ELEVATED` and `CRITICAL` actions pause cleanly until the user clicks **Approve** or **Deny** (plus an instant **Kill Switch** to cancel running tasks).
* **Planned Upgrade:** Pre-execution diff previews and `.eunice_undo/` file snapshots for 1-click rollback.

### 💡 Innovation 3: Sovereign Memory (30-Day TTL + User-Only Long-Term Vault)
* **Short-Term Memory:** Rolling 30-day TTL and per-session message cap so active single chats continue seamlessly while stale clutter cleans up automatically.
* **Long-Term & Skill Memory:** Embedded SQLite Vector DB with offline keyword-overlap fallback, UTC timestamps, deduplication, secret-guard blocking, and a minimum relevance threshold (`>= 0.35`) so weak matches never confuse small 3B models.

### 💡 Innovation 4: "THE SOUL" (Jarvis Competence + TARS Personality Dials)
* A self-contained, file-based identity layer (`identity.md`, `personality.yaml`, `user_profile.yaml`) with adjustable sliders (`Humor`, `Honesty`, `Bluntness`, `Proactivity`) that hot-reload across every model you pick.

### 💡 Innovation 5: Contract-Driven `execution <- driver -> core` Architecture
* Core orchestration never hardcodes specific apps. Every tool publishes typed Pydantic contracts into `ConnectorRegistry` → `ContractMenuBuilder` → `ExecutionDriver`, rejecting malformed AI calls before any OS action runs.

### 💡 Innovation 6: Future Roadmap Features
* **Zero-Trust MCP Host + `SKILL.md` Compatibility:** Support Linux Foundation AAIF standards (`MCP` + `Agent Skills`) wrapped inside EUNICE's permission gates and indirect prompt-injection guards.
* **Learn-Once, Run Zero-AI Playbooks:** Save verified task DAGs so repeated weekly workflows execute deterministically in milliseconds with zero GPU usage.
* **Local-First Smart Escalation:** Keep 100% of private files/memory local while allowing opt-in escalation of anonymized, non-sensitive reasoning steps when needed.
* **Native Windows Tray + `Alt+Space` Hotkey:** Escape the browser tab into an instant system-wide overlay.

---

## 📂 5. Project Structure (`eunice/`)

Built with strict **Onion / Layered Encapsulation** so new apps and features can be added without touching core code:

```text
eunice/
├── main.py                         <-- Master system entrypoint
├── GOAL.md                         <-- Project vision, problems, solutions & innovations
├── TECH_STACK_AND_SETUP.md         <-- Tech stack & setup guide
├── requirements.txt                <-- Python & system dependencies
│
├── core/                           <-- [THE BRAIN] Cognitive Kernel (Zero DB/HTTP coupling)
│   ├── orchestrator.py             <-- Task execution loop, safety gate & verification
│   ├── soul/                       <-- THE SOUL (identity.md, personality.yaml, user_profile.yaml)
│   ├── memory/                     <-- Onion Memory (domain/ ports & guard -> services/ ST & LT)
│   ├── tasks/                      <-- Hybrid Task Manager (AUTO | CHAT | TASK, Runner, Service)
│   ├── planning/                   <-- GoalDecomposer, DependencyGraph, Replanner
│   ├── safety/                     <-- RiskEvaluator, PolicyEngine, ApprovalGate
│   ├── context/                    <-- WorkingScratchpad, TokenBudgetManager, ContextBuilder
│   ├── verification/               <-- ActionVerifier & QualityChecker
│   ├── state/                      <-- TaskGraphRegistry & InternalEventBus
│   └── schemas/                    <-- Universal Pydantic contracts & events
│
├── models/                         <-- [THE ENGINE] OllamaClient (num_ctx, JSON mode), TrafficCopRouter, LifecycleManager
├── driver/                         <-- [MIDDLEWARE] DI DriverContainer & ContractMenuBuilder
│
├── execution/                      <-- [THE HANDS] Pluggable Feature Connectors (execution <- driver -> core)
│   ├── driver.py                   <-- Generic ExecutionDriver (zero hardcoded tools)
│   ├── connectors/                 <-- BaseAppConnector, ConnectorRegistry & gmail/ (OAuth2)
│   ├── filesystem/                 <-- Safe file operations + PathGuard
│   ├── system/                     <-- Typed CPU, RAM, battery, disk & process telemetry
│   ├── web/                        <-- Zero-key DuckDuckGo search & clean HTML scraper
│   ├── terminal/                   <-- Timeout-bounded PowerShell/CMD runner
│   └── mcp/                        <-- Model Context Protocol host (planned Phase 2)
│
├── storage/                        <-- [THE MEMORY VAULT] Hexagonal Persistence (DI)
│   ├── factory.py                  <-- DatabaseFactory DI container
│   ├── contracts/                  <-- IConversationRepository, ITaskRepository, IVectorRepository
│   ├── drivers/                    <-- SQLiteDriver (WAL mode) & PostgresDriver
│   ├── engines/                    <-- sqlite/, postgres/, vector/ (cosine + keyword fallback)
│   ├── migrations/                 <-- Schema & incremental column migrator
│   ├── seeds/                      <-- First-run welcome session & templates
│   └── secrets/                    <-- Git-ignored OAuth credentials & tokens
│
├── foundation/                     <-- [PLATFORM PLUMBING] Isolated from domain logic
│   ├── api/                        <-- FastAPI server, REST & SSE endpoints
│   ├── bootstrap/                  <-- Preflight checks, SystemLifecycle DI root & AppRuntime
│   ├── config/                     <-- settings.yaml & Pydantic SecretSettings (.env)
│   └── utils/                      <-- Secret-masking logger
│
└── ui/                             <-- [THE FACE] ChatGPT-style dark-mode web interface
```

---

## 🎓 6. Academic & Startup Pitch

When evaluators or investors ask: **"Why build EUNICE when Big Tech and open-source agents already exist?"**

> *"Big Tech assistants (Microsoft Copilot/Recall, Apple Intelligence) force cloud ecosystems, hardware upgrades, and privacy compromises. Meanwhile, first-wave open-source agents gave LLMs unrestricted 'god mode' access—leading to credential-theft and RCE crises.*
>
> *EUNICE is a **Zero-Trust, Sovereign Local AI Operating Kernel**. By combining **Contract-Driven Execution**, **Human-in-the-Loop Risk Gates**, **30-Day Ephemeral + User-Only Long-Term Memory**, and **Think & Flush Inference**, it delivers safe, private, model-agnostic automation on everyday consumer laptops."*
