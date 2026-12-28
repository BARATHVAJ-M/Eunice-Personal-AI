# 🛠️ EUNICE: Complete Tech Stack, Setup Guide & Requirements

> **Comprehensive Technical Master Plan for the Sovereign Edge-Native AI System**

---

## 🏛️ 1. Complete Technology Stack by Layer

| Layer | Technology | Role & Purpose | Architectural Justification |
| :--- | :--- | :--- | :--- |
| **Local AI Inference Engine** | **Ollama** | Local model execution & GPU/CPU offloading | Industry standard for running local GGUF models on consumer laptops; exposes clean REST endpoints; zero cloud dependencies. |
| **Language Models (SLMs)** | **Llama 3.2 (3B)**<br>**Qwen 2.5 (3B/7B)**<br>**DeepSeek-R1 (1.5B/7B)** | Cognitive reasoning, goal decomposition, and chat | 3B models run fast on standard 8GB RAM laptops; 7B models provide deep coding/planning logic when needed. |
| **Inference Optimization** | **"Think & Flush"** (`keep_alive=0s`) | Power & thermal management | Automatically purges models from VRAM immediately after planning, saving up to 90% battery and stopping fan noise. |
| **Backend & API Gateway** | **FastAPI** + **Uvicorn** | High-performance async web server & REST/SSE bus | Native `asyncio`, sub-millisecond overhead, built-in OpenAPI documentation, and effortless Server-Sent Events (SSE). |
| **Data Contracts & Validation** | **Pydantic v2** | Strict schemas for Tasks, Steps, Messages, and Approvals | Rust-backed validation core; ensures zero data corruption between UI, LLM, and tools. |
| **Database & Persistence** | **SQLite 3 (WAL Mode)** | Local relational database for conversations and audit logs | Zero-configuration, serverless, single-file embedded DB; WAL (Write-Ahead Logging) enables high-concurrency read/write. |
| **Configuration & Secrets** | **PyYAML** + **.env** | Two-tier settings and secret credential vault | Separates public preferences (`settings.yaml`) from private credentials (`.env`), enforced by strict `.gitignore`. |
| **Execution & Shell Engine** | **PowerShell & CMD** via Python `asyncio.subprocess` | Laptop operating system control & script execution | Native Windows automation without installing external bulky runtimes; supports timeouts and exit code checks. |
| **Tool Calling Protocol** | **Model Context Protocol (MCP)** | Open standard tool integration | Standard protocol allowing plug-and-play connections to local MCP tools and external services. |
| **Application Adapters** | **Google Gmail API v1**<br>**VS Code CLI (`code`)**<br>**Python Filesystem (`pathlib`)** | Direct app control without fragile pixel-clicking | 100x faster and mathematically reliable compared to vision-based screen clicking. |
| **Sensory & Web Layer** | **DuckDuckGo Lite** + **BeautifulSoup4** + **HTTPX** | Zero-key web search & clean HTML text extraction | Provides real-time internet context to offline models without requiring paid search API keys. |
| **Presentation (Frontend UI)** | **HTML5** + **Vanilla ES6+ JS** + **CSS3 Variables** | ChatGPT-style desktop chat & control dashboard | Zero heavy Node.js / `node_modules` build step; instant load times, dark-mode native aesthetics, and real-time SSE token streaming. |
| **Safety & Governance** | **EUNICE Policy Engine & Approval Gate** | Human-in-the-Loop confirmation | Threat-pattern scanning; freezes execution on destructive actions until approved by the user. |

---

## 💻 2. System Hardware & Environment Requirements

### Minimum Hardware Requirements (Runs Smoothly)
* **Processor (CPU):** Intel Core i5 (8th Gen+) or AMD Ryzen 5 (3000 series+).
* **RAM:** 8 GB DDR4.
* **Storage:** 10 GB free SSD space (for OS, Ollama, and one 3B model).
* **GPU:** Integrated Intel UHD / Iris Xe or AMD Radeon Graphics (runs via CPU/RAM).
* **OS:** Windows 10 / 11 (64-bit).

### Recommended Hardware Requirements (Optimal Performance)
* **Processor (CPU):** Intel Core i7 / i9 or AMD Ryzen 7 / 9.
* **RAM:** 16 GB DDR4/DDR5.
* **Storage:** 25 GB free NVMe SSD space.
* **GPU:** NVIDIA GeForce RTX 2060 / 3050 / 4060 (4GB–8GB VRAM) for near-instant inference.
* **OS:** Windows 11 (64-bit) with PowerShell 7+.

---

## 📦 3. Software & Dependency Requirements List

### 1. System-Level Dependencies:
1. **Python 3.11 to 3.14** (64-bit) with `pip`.
2. **Ollama for Windows** (Download from [ollama.com](https://ollama.com/download/windows) or via `winget`).
3. **PowerShell 5.1+** (Pre-installed on all modern Windows laptops).
4. **Git for Windows** (Optional, for version control).

### 2. Python Packages (`requirements.txt`):
```text
# Web & API Framework
fastapi>=0.115.0
uvicorn>=0.30.0
pydantic>=2.0.0
httpx>=0.27.0

# Configuration & Security
pyyaml>=6.0.0

# Google Workspace / Gmail API
google-api-python-client>=2.150.0
google-auth-httplib2>=0.2.0
google-auth-oauthlib>=1.2.0

# Web Search & Scraping
beautifulsoup4>=4.12.0
requests>=2.31.0

# System Telemetry & Process Monitoring
psutil>=5.9.0
```

---

## 🚀 4. Step-by-Step Setup Guide (From Fresh Laptop to Running)

Follow this setup procedure to install and run EUNICE on any Windows laptop:

### Step 1: Install Ollama & Pull Models
1. Open PowerShell and run:
   ```powershell
   winget install Ollama.Ollama
   ```
2. Once installed, start the Ollama daemon and pull the lightweight default model:
   ```powershell
   ollama pull llama3.2:3b
   ```
   *(Optional for deep reasoning):*
   ```powershell
   ollama pull qwen2.5:7b
   ```

### Step 2: Set Up Python Dependencies
1. Navigate to the project folder:
   ```powershell
   cd "d:\AR app\FALLEN ANGEL\eunice"
   ```
2. Install all required libraries:
   ```powershell
   pip install -r requirements.txt
   ```

### Step 3: Configure Environment Credentials
1. Copy the `.env.example` template to `.env`:
   ```powershell
   Copy-Item "d:\AR app\FALLEN ANGEL\.env.example" "d:\AR app\FALLEN ANGEL\.env"
   ```
2. Open `.env` and verify the settings:
   ```ini
   OLLAMA_BASE_URL=http://127.0.0.1:11434
   EUNICE_SECRET_KEY=eunice_local_sovereign_kernel_secret_key_2026
   ```

### Step 4: (Optional) Activate Gmail Integration
1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create a project with the **Gmail API** enabled.
2. Download your OAuth 2.0 Client credentials file as `credentials.json`.
3. Save it as `eunice/storage/gmail_credentials.json`.

### Step 5: Boot EUNICE
Launch the unified master runner:
```powershell
python main.py
```
* EUNICE will verify Ollama, mount the SQLite database, launch the FastAPI server at `http://127.0.0.1:8000`, and open the ChatGPT-style interface in your browser.

---

## 🧪 5. Verification Checklist

To confirm the entire stack is healthy, run these test commands:

| Check | Command | Expected Output |
| :--- | :--- | :--- |
| **Python Version** | `python --version` | `Python 3.11.x` - `3.14.x` |
| **Ollama Daemon** | `curl http://127.0.0.1:11434/api/tags` | JSON listing of installed models |
| **Core Architecture** | `python -c "from eunice.core.orchestrator import CognitiveOrchestrator; print('OK')"` | `OK` |
| **Configuration Engine** | `python -c "from eunice.config import settings; print(settings.models.default_model)"` | `llama3.2:3b` |
| **Gmail Connector** | `python -c "from eunice.execution.connectors.gmail import GmailConnector; print('OK')"` | `OK` |
