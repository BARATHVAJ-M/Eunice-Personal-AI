# SYSTEM 15: EXTERNAL LOCAL LLM API BRIDGE (Architecture & Blueprint)

## I. Architectural Shift: The "Out-Of-Process" Engine
Originally, System 15 was designed to use the Android NDK and JNI to compile C++ code and run the LLM directly inside the EUNICE app's memory space. 

**However, to maximize flexibility and adhere to the Ultra-Low Memory architecture, this has been completely redesigned.**

The LLM will now run **outside the EUNICE app** as an independent, standalone local server on the phone. EUNICE will simply connect to it via a standard, generic REST API (OpenAI-compatible).

### Why this is a massive upgrade:
1. **Generic Model Support:** You can download *any* model (Llama-3, Qwen, Gemma) in GGUF format on your phone using a dedicated LLM app (like the Private Agent LLM runner, ChatterUI, or a Termux `llama-server`). As long as it exposes a local API port, EUNICE can connect to it instantly.
2. **Zero NDK Compilation:** We don't have to fight with complex C++ JNI bridges or CMake scripts.
3. **Memory Isolation:** The massive RAM footprint of the LLM is completely separated from EUNICE. If the LLM crashes due to memory limits, EUNICE stays alive and can automatically restart the connection.

---

## II. Complete System Diagram

```text
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ EUNICE DAEMON CORE (`:core` Process)                                                                                   │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ SYSTEM 02: LLM ROUTER (Kotlin HTTP Client)                                                                     │   │
│   │ - No heavy C++ weights loaded in EUNICE memory.                                                                │   │
│   │ - Formats EUNICE context into a standard JSON payload.                                                         │   │
│   │ - Maintains a persistent streaming HTTP connection.                                                            │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼ Localhost Network Boundry (HTTP/REST via Port 8080)
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ EXTERNAL LOCAL LLM APP (Private Agent LLM / Termux Server)                                                             │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ LOCAL INFERENCE SERVER (`llama.cpp` server backend)                                                            │   │
│   │ - Runs independently on the Android Phone.                                                                     │   │
│   │ - User downloads `.gguf` files and loads them here.                                                            │   │
│   │ - Exposes a generic OpenAI-compatible endpoint: `http://localhost:8080/v1/chat/completions`                    │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## III. Implementation Strategy (The Generic API Bridge)

To make EUNICE completely model-agnostic, the connection will use the industry-standard OpenAI API format. Almost all local LLM runners (like `llama.cpp`'s server) natively support this format.

### 1. The Dynamic Connection Configuration
EUNICE will include a settings menu allowing you to dynamically point it to whatever app or port is running the LLM:
- **Base URL:** `http://localhost:8080/v1`
- **Model Name:** `llama-3.2-1B-instruct` (EUNICE will just pass whatever is loaded).

### 2. The Kotlin HTTP Bridge (Replacing JNI)
Instead of `NativeLlamaBridge.kt`, EUNICE will use a lightweight asynchronous HTTP client (like OkHttp or Ktor) to stream tokens.

```kotlin
// Example of the new System 15 API Bridge
val requestBody = JSONObject().apply {
    put("model", "local-model")
    put("messages", jsonArrayOf(
        JSONObject().put("role", "system").put("content", "You are EUNICE..."),
        JSONObject().put("role", "user").put("content", "Turn on the WiFi.")
    ))
    put("stream", true) // Ensures we get real-time token streaming
}

val request = Request.Builder()
    .url("http://localhost:8080/v1/chat/completions")
    .post(requestBody.toString().toRequestBody("application/json".toMediaType()))
    .build()

// OkHttp streams the response back token by token with near-zero latency
```

---

## IV. Execution Flow
1. **Model Download:** You download a new model `.gguf` to your phone's Downloads folder.
2. **Server Boot:** You open your dedicated local LLM app (Private Agent's LLM wrapper) and press "Start Server" on port `8080`.
3. **EUNICE Execution:** When EUNICE needs to think (Tier 3 Escalation), it sends the prompt via HTTP `POST` to `localhost:8080`.
4. **Action Routing:** EUNICE receives the JSON stream, parses the text, and executes the Android action or TTS voice.

### V. Advantages over the Old JNI Architecture
- **Upgradability:** When a new model comes out, you don't need to recompile EUNICE. You just load the `.gguf` into the external server app.
- **Stability:** JNI C++ crashes take down the entire Android OS process. HTTP timeouts are easily caught and handled by Kotlin `try/catch` blocks.
- **Console Compatibility:** If you eventually want the Lubuntu Laptop to run the heavy LLM instead of the phone, you literally just change the EUNICE settings URL from `http://localhost:8080` to `http://192.168.x.x:8080` (the laptop's IP). Zero code changes required!