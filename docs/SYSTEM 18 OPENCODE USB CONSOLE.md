# SYSTEM 18: OPENCODE USB CONSOLE ARCHITECTURE & HIGH-TECH UI

## 1. Core Purpose
To transform a low-spec laptop (4GB RAM, running Lubuntu from a 16GB USB 2.0 drive) into a high-tech execution sandbox and **Advanced Graphical Terminal**. The Android phone (EUNICE) will act as the master "Brain," generating code, thinking, and debugging. The Lubuntu laptop will act as the stunning visual frontend and remote code execution environment.

This mirrors how remote AI coding agents work over a hardwired USB connection, completely offloading the heavy UI graphics and code compilation to the laptop, keeping the phone operating at Ultra-Low Memory.

> [!IMPORTANT]
> The entire laptop and phone are connected strictly via USB. Because of this isolated master-slave constraint, make absolutely sure that *everything* (all dependencies, compilers, and the OpenCode runtime) is built and configured to run entirely on the console.

## 2. Hardware Roles & Constraints
- **The Brain (Android Phone - System 13):**
  - **Constraints:** Must be capable of running the LLM in memory, but optimized for efficiency (using lower-parameter models suited for phones).
  - **Role:** Executes 100% of all AI processing, FSM logic, LLM generation, and memory storage. It does **everything**.
  - **UI Design:** Operates as a highly minimalist chat interface (similar to the standard ChatGPT/Gemini mobile app) built by heavily modifying your existing `Private Agent` codebase. It consumes almost no UI memory.
- **The Sandbox & Display (Lubuntu Laptop - System 18):**
  - **Constraints:** Extremely limited RAM (4GB). It **cannot** handle heavy tasks, LLM processing, or large data transformations.
  - **Role:** Acts strictly as a "dumb terminal," code storage sandbox, and multimedia display unit. It only receives signals from the phone to compile code or render media.
  - **UI Design:** The laptop screen displays the **"Age of Ultron" EUNICE High-Tech UI**. It handles all rich media rendering. The UI explicitly displays real-time telemetry (CPU, RAM, Disk) for *both* the phone and the laptop.

## 3. Communication Bridge (USB TCP)
Instead of relying on Wi-Fi which can be unstable or drain battery, the phone is physically connected via USB.
- **Protocol:** `ADB Reverse Port Forwarding` or `USB Tethering`.
  - Command: `adb reverse tcp:3000 tcp:3000`
  - This allows the `opencode` client on the phone to securely communicate with the laptop with zero latency.

## 4. The High-Tech Lubuntu Console UI
Instead of stripping down the `opencode` repo to just a PTY server, the laptop frontend will be built out to match the stunning "Age of Ultron" EUNICE aesthetic. 

### A. Advanced Media & Rendering Capabilities
The laptop console will not just be a terminal of green text. It will feature:
1. **Rich Media Rendering:** The UI can natively display generated images and play videos inline directly within the console output.
2. **Contextual Summarization Panels:** When EUNICE processes heavy logs or documents, the console UI dynamically generates summary widgets alongside the raw PTY stream.
3. **Visual Holographic Aesthetics:** Emulates the glowing, multi-layered golden/blue sphere matrix. The graphics render on the Lubuntu desktop via WebGL/CSS3 inside the OpenCode frontend, sparing the phone's GPU entirely.

### B. Laptop Backend (OpenCode Server)
- **Execution:** Runs the OpenCode API server using `Bun`. 
- **Capabilities:** Exposes endpoints for creating/editing files (`Bun.file()`), and opening persistent PTY (Pseudo-terminal) environments to run bash commands, compilers, or test scripts.

### C. Phone (Embedded OpenCode Client)
- EUNICE utilizes the **OpenCode Client SDK** (`HttpApi`) natively in Kotlin.
- EUNICE's Code Writer Agent (AGENT_04) is rewritten to format outputs not just as text, but as actionable network requests mapped to the High-Tech UI on the laptop.

## 5. Execution Flow (The "Agentic Loop")
1. **Context Loading:** EUNICE reads the project's `AGENTS.md` and `CONTEXT.md` to understand the codebase.
2. **Code Generation:** EUNICE writes the code on the phone.
3. **File Write:** The phone sends an HTTP POST request to the laptop's `opencode` server to overwrite the target script.
4. **Execution & UI Trigger:** The phone sends a PTY execution command.
5. **High-Tech Display:** The laptop executes the code, streams the terminal `stdout/stderr`, and dynamically renders any requested images or videos in the "Age of Ultron" styled UI components.
6. **Self-Healing:** If the terminal returns an error, EUNICE's FSM automatically reads the error, re-prompts the LLM, rewrites the code, and loops until the test passes.

## 6. Implementation Roadmap
1. **Android Side (System 13):** Continue adapting the `Private Agent` app into a minimalist ChatGPT-style UI. Strip all 3D holographic shader code from the Android codebase.
2. **Lubuntu Side (System 18):** Expand the `opencode` frontend to include the "Age of Ultron" aesthetics.
3. **Media Pipeline:** Build the `opencode` web frontend to intercept media links (images/videos) and render them inline with the glowing UI wrappers.
