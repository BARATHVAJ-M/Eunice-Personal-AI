# SYSTEM 17: DUAL-DEVICE CONSOLE & EXTERNAL WORKSTATION SYSTEM (Architecture & Implementation Blueprint)

## 1. Executive Core Concept & System Mandate

System 17 defines the extension of the personal EUNICE AI ecosystem across a two-device hardware architecture comprising a **Primary Phone (Brain/Controller)** and an **External Laptop (Console/Workstation)**.

```
                         AI ASSISTANT
                              │
                              ▼
                       PHONE / CORE (The Brain)
                ┌──────────────────────────┐
                │ AI Reasoning Runtime     │
                │ Intent Router & Router   │
                │ Decision Engine          │
                │ Data Ownership & Memory  │
                │ Security & Policy Engine │
                │ Task Orchestration (DAG) │
                └────────────┬─────────────┘
                             │
                  Communication Transport
                 USB (AOA/ADB) / Wi-Fi (mDNS)
                             │
                              ▼
                    LAPTOP / CONSOLE (The Extension)
                ┌──────────────────────────┐
                │ Dedicated Console UI     │
                │ KVM Input Intake         │
                │ Large Screen Render      │
                │ Audio / Media Endpoint   │
                │ Controlled Task Worker   │
                └──────────────────────────┘
```

### Core Axioms:
1. **PHONE IS THE SOLE BRAIN:** All reasoning, context evaluation, security auditing, memory lifecycle decisions, and intent routing reside exclusively on the Android phone.
2. **LAPTOP IS A CONTROLLED CONSOLE:** The laptop operates as a display, peripheral intake, and sandboxed task-worker extension. It never runs an independent LLM brain, does not replace the Android OS, and does not pool CPU/RAM into a unified NUMA state.
3. **INDEPENDENCE & ASYMMETRY:** The phone functions 100% autonomously when the laptop is disconnected. When connected, the laptop presents a dedicated non-mirrored assistant UI while the user continues to use standard mobile Android apps on the phone without interruption.
4. **LOW-POWER HARDWARE COMPATIBILITY:** Designed specifically to target budget/legacy hardware specs (e.g., ASUS X509M: Intel Celeron N4020/N4100, 4GB RAM, Intel Wi-Fi AC 9461) running an auto-booting lightweight Linux daemon and kiosk UI.

---

## 2. System Architecture & Component Division

### 2.1 Responsibilities Matrix

| System Component | Phone (Android Daemon `:core`) | Laptop Console (`eunice-console-agent`) |
| :--- | :--- | :--- |
| **AI Reasoning & LLM** | **Primary Owner** (GGUF Tier 3 / Regex Tier 1) | **None** (Executes code/scripts only when instructed) |
| **User Data & Memory** | **Primary Owner** (SQLite, ObjectBox RAG) | **None** (Ephemeral task cache only) |
| **Security & HITL Policy**| **Primary Owner** (`System 11` Authorization) | **Enforcer** (Validates incoming token signature) |
| **Interface / Display** | Native Android UI / HUD (`System 13`) | **Dedicated Assistant Console UI** (Tauri/Webview) |
| **Peripheral Intake** | Phone Mic, Touch, Motion (`System 07`) | Laptop Keyboard, Mouse/Touchpad, WebCam |
| **Task Execution** | Mobile APIs, Phone Intents, Call/SMS | Browser automation, Python scripts, Terminal, IDE |
| **Connection Lifecycle**| Master Host Listener / Initiator | Client Agent & Auto-Discovery Advertiser |

---

## 3. Communication Transport & Protocol Specification

### 3.1 Physical Transport Layer

```
┌────────────────────────────────────────────────────────────────────────┐
│                   PHYSICAL COMMUNICATION LAYER                         │
│                                                                        │
│  [ PRIMARY HARDLINK ]                                                  │
│  USB Type-C Cable                                                      │
│  ├── Android Open Accessory (AOA 2.0) Protocol                         │
│  ├── ADB Port Forwarding Loopback (`tcp:9090` -> `localhost:9090`)     │
│  └── USB Tethering CDC-ECM (Virtual Ethernet NIC 192.168.42.x)         │
│                                                                        │
│  [ SECONDARY WIRELESS FALLBACK ]                                       │
│  Local Wi-Fi (802.11ac / Wi-Fi Direct)                                 │
│  ├── mDNS / NSD (Network Service Discovery) `_eunice-console._tcp`     │
│  └── Encrypted WebSocket over TLS 1.3                                  │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Primary Transport (USB - Zero Latency):**
   * Operates over USB via `AOA 2.0` (Android Open Accessory) or `ADB Port Forwarding` (`adb forward tcp:9090 tcp:9090`).
   * Provides guaranteed packet delivery, $<2\text{ ms}$ latency, continuous phone charging, and immunity to Wi-Fi noise.
2. **Secondary Transport (Wi-Fi Local - Wireless Mode):**
   * Uses `mDNS` (Multicast DNS via Android `NsdManager` & Linux `Avahi`) to broadcast `_eunice-console._tcp.local.`.
   * Automatically pairs when both devices are on the same local subnet.

### 3.2 Structured JSON RPC 2.0 Protocol

All communication between Phone and Laptop uses a strict, strongly-typed JSON schema over framed TCP/WebSocket sockets. Arbitrary shell injection is strictly prohibited.

#### A. Command Request Schema (Phone $\rightarrow$ Laptop)
```json
{
  "jsonrpc": "2.0",
  "request_id": "req_8f91a2b4-7c3e-4d1a",
  "action": "EXECUTE_TASK",
  "target_capability": "python_runner",
  "parameters": {
    "script_name": "analyze_csv.py",
    "working_dir": "/tmp/eunice_workspace",
    "timeout_ms": 15000,
    "arguments": ["--file", "data.csv"]
  },
  "priority": "HIGH",
  "timestamp": 1786715637,
  "authorization": {
    "auth_token": "a4f890c2b...",
    "risk_tier": "TIER_2_WRITE",
    "hitl_approved": true
  }
}
```

#### B. Command Response Schema (Laptop $\rightarrow$ Phone)
```json
{
  "jsonrpc": "2.0",
  "request_id": "req_8f91a2b4-7c3e-4d1a",
  "status": "COMPLETED",
  "result": {
    "exit_code": 0,
    "stdout": "Processed 4200 rows successfully.",
    "output_artifacts": ["/tmp/eunice_workspace/summary.json"]
  },
  "error": null,
  "metrics": {
    "execution_time_ms": 1240,
    "peak_ram_mb": 42.5,
    "cpu_usage_pct": 18.2
  }
}
```

#### C. Real-Time Streaming & Event Protocol (Laptop $\leftrightarrow$ Phone)
* **KVM Event (Laptop $\rightarrow$ Phone):** Transmits keystrokes or Console UI clicks (`CONSOLE_USER_INPUT`).
* **Progress Stream (Laptop $\rightarrow$ Phone):** Streams stdout/stderr chunks (`TASK_PROGRESS_CHUNK`).
* **Console Sync (Phone $\rightarrow$ Laptop):** Pushes active LLM token stream, phone battery state, notifications, and DAG task state (`CONSOLE_STATE_UPDATE`).

---

## 4. Laptop Agent & Security Architecture (`eunice-console-agent`)

The Laptop Agent is a lightweight Rust or Go daemon compiled for Linux x86_64 (`systemd` service) running with restricted unprivileged user permissions (`eunice-worker`).

```
┌────────────────────────────────────────────────────────────────────────┐
│ LAPTOP AGENT (`eunice-console-agent`) ARCHITECTURE                      │
│                                                                        │
│ ┌────────────────────────────────────────────────────────────────────┐ │
│ │ 1. Transport Listener (AOA / USB Socket / TLS WebSocket)          │ │
│ └───────────────────────────────┬────────────────────────────────────┘ │
│                                 │ Raw Frame Packet                     │
│                                 ▼                                      │
│ ┌────────────────────────────────────────────────────────────────────┐ │
│ │ 2. Cryptographic Handshake & Auth Verifier (Ed25519 / HMAC)        │ │
│ └───────────────────────────────┬────────────────────────────────────┘ │
│                                 │ Verified Request                     │
│                                 ▼                                      │
│ ┌────────────────────────────────────────────────────────────────────┐ │
│ │ 3. Command Validation & Capability Guard                           │ │
│ │    - Checks if requested capability is advertised & enabled        │ │
│ │    - Enforces File Path Sandboxing (`/home/eunice/workspace`)     │ │
│ └───────────────────────────────┬────────────────────────────────────┘ │
│                                 │ Authorized Dispatch                  │
│                                 ▼                                      │
│ ┌────────────────────────────────────────────────────────────────────┐ │
│ │ 4. Isolation Execution Worker Pool (Subprocess Process Manager)     │ │
│ │    ┌─────────────┐   ┌─────────────┐   ┌─────────────────────────┐ │ │
│ │    │ Browser     │   │ Terminal/   │   │ Display / UI Render     │ │ │
│ │    │ Controller  │   │ Python      │   │ Driver                  │ │ │
│ │    └─────────────┘   └─────────────┘   └─────────────────────────┘ │ │
│ └────────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Capability Advertising Model
Upon connection, the laptop agent sends its dynamic capability manifest to the phone. The phone's `System 01` Orchestrator uses this manifest to map DAG task nodes.

```json
{
  "event": "CAPABILITY_ANNOUNCE",
  "device_id": "laptop_asus_x509m",
  "capabilities": {
    "display": {"enabled": true, "resolution": "1920x1080", "refresh_rate": 60},
    "keyboard": {"enabled": true, "layout": "us"},
    "mouse": {"enabled": true, "type": "touchpad_and_usb"},
    "browser_automation": {"enabled": true, "engine": "playwright_chromium"},
    "script_execution": {"enabled": true, "runtimes": ["python3", "bash", "node"]},
    "file_workspace": {"enabled": true, "path": "/home/eunice/workspace", "max_quota_mb": 10000},
    "audio_output": {"enabled": true, "driver": "pipewire"},
    "system_terminal": {"enabled": true, "restricted_shell": true}
  },
  "system_resources": {
    "total_ram_mb": 3840,
    "available_ram_mb": 2450,
    "cpu_cores": 2,
    "cpu_model": "Intel Celeron N4020",
    "battery_pct": 88,
    "is_charging": true
  }
}
```

### 4.2 Security & Threat Boundaries
1. **Mutual Authentication:** Device pairing establishes a 256-bit Ed25519 key pair stored in Android `KeyStore` on the phone and `/etc/eunice/security.key` on the laptop.
2. **Command Allowlisting:** The laptop agent enforces strict parameter sanitation. It rejects commands containing shell chaining operators (`&&`, `;`, `|`, `` ` ``) unless dispatched explicitly through the sandboxed `script_execution` capability.
3. **Workspace Sandboxing:** All file read/write operations delegated to the laptop are restricted strictly to `/home/eunice/workspace/` via Linux `unshare` or `systemd-exec` sandboxing.

---

## 5. Console UI Architecture (Dedicated Dual-Screen Experience)

The Laptop UI is **NOT** a screen mirror of Android. It is an independent, high-density desktop assistant workspace built using **Tauri** (Rust backend + Web frontend) or **Lightweight Electron/Webview**, consuming $< 80\text{ MB}$ RAM on Linux.

```
```
--------------------------------------------------------------------------------
                     EUNICE DESKTOP ASSISTANT CONSOLE
--------------------------------------------------------------------------------
 [ DUAL-DEVICE TELEMETRY ]                  [ ACTIVE TASK / DAG PLAN ]     
 PHONE (Brain)  : CPU: 45% | RAM: 2.1GB/8GB | DISK: 64GB/128GB | BATT: 92%
 CONSOLE (Disp) : CPU:  5% | RAM: 150MB/4GB | DISK: 2GB/16GB   | USB: Tethered
--------------------------------------------------------------------------------
 [ ASSISTANT CONVERSATION & WORKSPACE ]
 USER: "Generate an image of the Ultron matrix and show me."
 EUNICE: "Generating on phone... Render complete. Displaying on Console."
 
 [ WORKSPACE PREVIEW / MEDIA RENDERER ]
 ┌────────────────────────────────────────────────────────────────────────────┐
 │  (Laptop Console natively renders Images, plays Videos, and renders code)  │
 │  [IMAGE_RENDER: Gemini_Generated_Image_my6spumy6spumy6s.png]               │
 └────────────────────────────────────────────────────────────────────────────┘
--------------------------------------------------------------------------------
 [ CONSOLE LOG ]
 [12:04:12] Input intake -> Transmitted to Phone
 [12:04:13] Phone LLM Gen -> Output received
 [12:04:15] Media signal received. Rendering image locally on Console.
--------------------------------------------------------------------------------
 [ INPUT BAR ]: Type command or press [SPACE] for Voice Mode...
--------------------------------------------------------------------------------
```

---

## 6. End-to-End Command & Task Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant LaptopUI as Laptop Console UI
    participant LaptopAgent as Laptop Agent Daemon
    participant USB as Transport (USB/Wi-Fi)
    participant PhoneCore as Phone System 01 (Orchestrator)
    participant PhonePolicy as Phone System 11 (Policy Engine)

    User->>LaptopUI: Types: "Summarize budget.csv on my laptop"
    LaptopUI->>LaptopAgent: Transmits KVM Event
    LaptopAgent->>USB: Encrypted Packet (`CONSOLE_USER_INPUT`)
    USB->>PhoneCore: Intake Payload
    PhoneCore->>PhoneCore: Intent Analysis (Tier 1 Regex / Tier 3 LLM)
    PhoneCore->>PhonePolicy: Risk Check (File Read: Low Risk, Script Exec: Medium Risk)
    PhonePolicy-->>PhoneCore: Approved (Rule-based Auto Permitted)
    PhoneCore->>PhoneCore: Build DAG Plan (Node: Delegate to Laptop)
    PhoneCore->>USB: Send Structured Command (`EXECUTE_TASK`)
    USB->>LaptopAgent: Dispatched JSON-RPC Request
    LaptopAgent->>LaptopAgent: Validate Token & Sandbox Path
    LaptopAgent->>LaptopAgent: Spawns Python Worker (`analyze_budget.py`)
    loop Task Execution & Output Streaming
        LaptopAgent->>USB: Stream Progress (`TASK_PROGRESS_CHUNK`)
        USB->>PhoneCore: Forward Progress Update
        PhoneCore->>USB: Update Console State Flow
        USB->>LaptopUI: Render Progress Bar & Output Lines
    end
    LaptopAgent->>USB: Final Result Payload (`COMPLETED`)
    USB->>PhoneCore: Return Output Artifacts
    PhoneCore->>PhoneCore: Store Summary in Phone System 08 (Memory DB)
    PhoneCore->>USB: Push Final Response to Console UI
    USB->>LaptopUI: Render Completed Summary Screen
```

---

## 7. Workload Delegation & Routing Matrix

The Phone Orchestrator (`System 01` / `System 16`) evaluates task characteristics using the following decision tree:

```
                            INCOMING TASK NODE
                                    │
                     Is Laptop Connected & Authenticated?
                                   / \
                                NO   YES
                               /       \
      Execute on Phone Core           Check Required Capabilities
      (Subject to Mobile Limits)                 │
                                    Is Task Computer Heavy / Laptop Specific?
                                    (Desktop Browser, Heavy File Processing,
                                     IDE/Terminal, Large Screen Display)
                                               / \
                                             NO   YES
                                            /       \
                                  Execute on Phone  Delegate to Laptop Agent
                                  (Keep Phone OS)   (Via Structured Protocol)
```

### Delegation Matrix:

| Task Type | Target Execution Device | Justification & Rationale |
| :--- | :--- | :--- |
| **Voice Wake Word / STT** | **Phone Core** | Phone hardware DSP is optimized for low-power continuous listening (`System 07`). |
| **Intent Routing & LLM Reasoning** | **Phone Core** | Preserves phone as sole master brain; guarantees identical behavior offline. |
| **Desktop Web Scraping (Playwright)** | **Laptop Worker** | Avoids mobile browser rendering limits and heavy DOM tree RAM overhead. |
| **Python Data Processing / Code Exec**| **Laptop Worker** | Leverages laptop x86_64 architecture for terminal/script execution. |
| **Personal RAG Search & Encryption**| **Phone Core** | Keeps private SQLite/ObjectBox memory encrypted exclusively on phone storage. |
| **Large Screen Document Preview** | **Laptop Console UI**| Rendered on laptop display for superior user workspace ergonomics. |

---

## 8. Laptop OS Specification, Boot & Auto-Start Configuration

### 8.1 Base OS Selection for Budget Hardware (ASUS X509M Target)
* **Distribution:** **Debian 12 Minimal (Bookworm)** or **Lubuntu / Linux Mint XFCE edition** (64-bit).
* **Footprint:** Idle RAM usage $< 350\text{ MB}$, Boot time $< 12\text{ seconds}$ on SATA/NVMe SSD.

### 8.2 Zero-Touch Appliance Boot Workflow

```
┌────────────────────────────────────────────────────────────────────────┐
│ ZERO-TOUCH AUTO-START BOOT SEQUENCE                                   │
│                                                                        │
│  [POWER ON LAPTOP]                                                     │
│        │                                                               │
│        ▼                                                               │
│  GRUB Linux Kernel Boot (Quiet Mode, Custom Splash Screen)            │
│        │                                                               │
│        ▼                                                               │
│  Systemd Service 1: `eunice-console-agent.service` (Auto-Starts Daemon)│
│        │                                                               │
│        ▼                                                               │
│  Systemd Service 2: `eunice-kiosk-ui.service` (Direct Openbox/Wayland) │
│        │                                                               │
│        ▼                                                               │
│  Laptop Agent broadcasts mDNS & Listens on USB ADB Loopback            │
│        │                                                               │
│        ▼                                                               │
│  Console UI Displays: "WAITING FOR PHONE CONNECTION..."                │
│        │                                                               │
│        ▼                                                               │
│  [PHONE PLUGGED IN / CONNECTED TO WI-FI]                               │
│        │                                                               │
│        ▼                                                               │
│  Handshake & Auth Complete -> CONSOLE SWITCHES TO ONLINE              │
└────────────────────────────────────────────────────────────────────────┘
```

#### Systemd Service Specification (`/etc/systemd/system/eunice-console-agent.service`)
```ini
[Unit]
Description=EUNICE Laptop Console Agent Daemon
After=network.target sound.target

[Service]
Type=simple
User=eunice
WorkingDirectory=/home/eunice
ExecStart=/usr/local/bin/eunice-console-agent --config /etc/eunice/agent.conf
Restart=always
RestartSec=3
Environment=DISPLAY=:0

[Install]
WantedBy=multi-user.target
```

---

## 9. Failure Modes, Disconnection & Recovery Protocol

1. **Abrupt USB Unplug / Wi-Fi Disconnect:**
   * *Laptop Behavior:* Console UI immediately drops to `OFFLINE / STANDBY` overlay with a 30-second reconnection countdown timer. Active local laptop workers (e.g. running python scripts) are paused or SIGTERM'd if unacknowledged.
   * *Phone Behavior:* `System 01` cancels active laptop-delegated DAG branches, archives pending results into `System 04` Notes as drafts (via the HITL Timeout protocol), and notifies the user via local phone TTS: *"Sir, laptop console disconnected. Task saved to drafts."*
2. **Laptop Agent Crash:**
   * `systemd` auto-restarts the daemon in 3 seconds. The agent reconnects to the phone using the active session token and resumes state seamlessly.
3. **Phone Reboot / Power Off:**
   * Laptop agent detects heartbeat socket timeout ($>6\text{ seconds}$), wipes ephemeral workspace cache, and returns Console UI to the initial lock screen.

---

## 10. Technical R&D Solutions (20 Questions Resolved)

1. **Is this architecture technically feasible?**  
   *Yes.* It decouples heavy desktop execution from core AI logic using framed RPC protocols over standard Android-to-Linux communication interfaces (AOA/ADB/Wi-Fi).
2. **What existing technologies can implement it?**  
   *Android SDK (`NsdManager`, `UsbManager`), Linux `systemd`, Rust/Go (`eunice-console-agent`), Tauri/Webview for Console UI, and JSON-RPC 2.0 over TLS/TCP.*
3. **What is the simplest working prototype?**  
   *An Android app running `System 01` sending a JSON request over ADB port forwarding (`localhost:9090`) to a Python script on the laptop that pops up a desktop notification.*
4. **What should communicate over USB vs. Wi-Fi?**  
   *USB for latency-critical KVM input, token streaming, and large binary file transfers. Wi-Fi for wireless remote status updates and local network commands.*
5. **How does the laptop identify the phone & vice versa?**  
   *Cryptographic mutual handshake using pre-shared Ed25519 public keys exchange during initial QR-code pairing.*
6. **How does pairing work?**  
   *Phone displays a setup QR code containing its public key and local port. Laptop camera or UI scans/inputs the code to establish an encrypted TLS bond.*
7. **How are commands and results represented?**  
   *Strict JSON-RPC 2.0 schemas with mandatory `request_id`, `action`, `parameters`, `authorization`, and status blocks.*
8. **How do real-time console updates work?**  
   *Bi-directional WebSocket event channels pushing state flows (LLM tokens, phone battery, task status) at 20Hz.*
9. **How are large files transferred?**  
   *Chunked binary stream over dedicated TCP socket sidechannels (`transfer_id`) with SHA-256 integrity verification.*
10. **How is task progress streamed?**  
    *Laptop agent streams stdout/stderr chunks via `TASK_PROGRESS_CHUNK` JSON frames back to the phone.*
11. **How are failures recovered?**  
    *Failed DAG nodes trigger the phone's `ARCHITECTURE EXTENSION HITL TIMEOUT` protocol, archiving state into SQLite drafts.*
12. **How are laptop capabilities discovered?**  
    *Dynamic discovery via `CAPABILITY_ANNOUNCE` JSON payload emitted by the laptop agent upon connection.*
13. **How does the phone decide task execution placement?**  
    *Decision matrix in `System 01` checking capability requirements, task type, resource requirements, and connection status.*
14. **Which tasks are realistic for low-end hardware (ASUS X509M)?**  
    *Web scraping, Python scripts, file management, document conversion, IDE/terminal commands, and desktop UI rendering.*
15. **Which tasks should NEVER be delegated to the laptop?**  
    *Core LLM inference, user memory database decryption, phone biometric authentication, and phone SMS/Call control.*
16. **How lightweight can laptop software become?**  
    *Agent daemon ~15MB RAM (Rust/Go) + Console UI ~65MB RAM (Tauri) = ~80MB total laptop footprint.*
17. **Can the system operate like a dedicated appliance?**  
    *Yes, by configuring Linux to auto-login into a custom X11/Wayland Kiosk mode running the Console UI fullscreen.*
18. **Does the phone need to mirror its screen?**  
    *No. The laptop runs its own native assistant console while the phone remains free for normal Android operations.*
19. **How is security preserved without granting remote root shell access?**  
    *By enforcing command parameter allowlists, capability isolation, sandboxed workspace folders, and HMAC signature verification.*
20. **Does this alter the existing 16 Systems architecture?**  
    *No. It cleanly integrates as System 17, extending `System 01` (Orchestrator), `System 05` (App Control), and `System 14` (IPC).*

---

## 11. Staged Implementation Plan (Phases 1 to 11)

### Phase 1: Basic Phone $\leftrightarrow$ Laptop Transport Setup
* **Objective:** Establish low-latency TCP bridge over USB (ADB port forwarding / AOA) and Wi-Fi (`mDNS`).
* **Components:** Android `UsbTransportManager` & Linux test socket listener.
* **Completion Criteria:** Reliable echo test sending 10,000 JSON packets over USB with 0% loss and $<5\text{ ms}$ latency.

### Phase 2: Laptop Agent Core Daemon (`eunice-console-agent`)
* **Objective:** Build background Linux service in Rust/Go that runs on startup.
* **Components:** Transport listener, `systemd` unit files, logging harness.
* **Completion Criteria:** Agent starts automatically on Linux boot and responds to ping requests.

### Phase 3: Dedicated Console UI (Tauri / Webview Kiosk)
* **Objective:** Create the desktop assistant dashboard interface.
* **Components:** Split panel layout (Status, Conversation, Task Log, Workspace Preview).
* **Completion Criteria:** UI renders cleanly on budget hardware (ASUS X509M) under 100MB RAM usage.

### Phase 4: Automatic Connection & Auto-Start Workflow
* **Objective:** Zero-touch startup from cold boot to online console.
* **Components:** Linux Kiosk auto-login configuration, phone background network listener.
* **Completion Criteria:** Plugging phone into booted laptop transitions UI from OFFLINE to ONLINE automatically.

### Phase 5: Structured JSON-RPC Command Protocol
* **Objective:** Enforce strict command and response payload structures.
* **Components:** Kotlin data model serializers & Rust payload parsers.
* **Completion Criteria:** Reject invalid/malformed JSON commands without agent crashes.

### Phase 6: Task Execution & Result Reporting Engine
* **Objective:** Delegate Python scripts and browser actions to laptop workers.
* **Components:** Subprocess manager, sandbox execution directory, progress streamer.
* **Completion Criteria:** Phone successfully requests python script execution on laptop and receives stdout response.

### Phase 7: Dynamic Capability Discovery
* **Objective:** Laptop advertises hardware specs and available software runtimes dynamically.
* **Components:** `CAPABILITY_ANNOUNCE` handler in phone `System 01`.
* **Completion Criteria:** Phone disables laptop-delegated options when laptop advertises missing tools (e.g. no Python).

### Phase 8: Cryptographic Security & Pairing System
* **Objective:** Prevent unauthorized laptops or phones from connecting.
* **Components:** QR code pairing flow, Ed25519 handshake, HMAC command signing.
* **Completion Criteria:** Unpaired laptop connection attempts are rejected immediately.

### Phase 9: Failure Recovery & Offline Synchronization
* **Objective:** Gracefully handle abrupt cable disconnects and crashes.
* **Components:** Phone DAG fallback logic, `System 04` draft note archiver.
* **Completion Criteria:** Disconnecting USB mid-task archives state to phone draft notes without app crashes.

### Phase 10: Low-Power Performance & Memory Optimization
* **Objective:** Optimize memory usage for low-end hardware.
* **Components:** CPU throttling checks, memory unmapping, idle socket pooling.
* **Completion Criteria:** Idle laptop software suite consumes $<80\text{ MB}$ total RAM.

### Phase 11: Production Appliance Packaging (Minimal Custom Linux)
* **Objective:** Create flashable USB/Disk image for dedicated console laptops.
* **Components:** Customized Debian 12 ISO / Buildroot image booting straight to console.
* **Completion Criteria:** Laptop powers on directly into EUNICE console UI with no visible Linux desktop or login prompts.

---

## 12. Final Architectural Verification Summary

* **Architecture Status:** **FULLY COMPATIBLE & SYSTEMATICALLY INTEGRATED**
* **Primary Role Maintained:** **PHONE = BRAIN / CONTROLLER | LAPTOP = CONSOLE / WORKSTATION WORKER**
* **Core File Added:** `SYSTEM 17 DUAL DEVICE CONSOLE ARCHITECTURE.md`
