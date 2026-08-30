# ENGINE 02: AI MODEL RUNTIME (Implementation Blueprint)

## 1. Core Purpose & Working Model
The AI Model Runtime is the physical execution layer for the LLM. While `ENGINE 01` handles the reasoning logic (prompting, context, tool selection), `ENGINE 02` is strictly responsible for managing the weights, memory allocation, and hardware acceleration (CPU/NPU/GPU) of the language model itself.

**Working Model:**
- Operates primarily using C++ bindings (via System 15) for frameworks like `llama.cpp` or MediaPipe.
- Dynamically loads and unloads 4-bit/8-bit quantized models (`.gguf` format) from device storage based on RAM availability.
- Completely abstracts the hardware complexity so System 01 just calls `generateResponse(prompt)`.

## 2. System Design & Architecture
The Runtime manages the lifecycle of the LLM process on the device.

```mermaid
graph TD
    A[Engine 01] -->|Inference Request| B[Runtime Manager]
    B --> C{Memory Check}
    C -->|Sufficient RAM| D[Load .gguf Weights to Memory]
    C -->|Low RAM| E[Trigger Engine 06 Zero-LLM Fallback]
    D --> F[Execute Token Generation]
    F -->|Stream Tokens| A
    F --> G[Cooldown Timer 30s]
    G -->|Idle| H[Unload Weights & Free RAM]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 15 (NDK Layer):** Direct bindings to the C++ inference engine.
- **System 01 / Engine 01:** Requests to load model, tokenize strings, or generate text.

**Outputs Sent To:**
- **Engine 01:** Raw string tokens streamed back asynchronously.
- **System 12 (Event Bus):** Broadcasts `MODEL_LOADED` or `OOM_ERROR` events.

## 4. Implementation Logic & Code Structure
**Dependencies:** `llama.cpp` Android JNI bindings.

**Core Interfaces (Kotlin/JNI):**
```kotlin
class LlamaRuntime(private val modelPath: String) {
    // JNI Native Methods
    private external fun loadModelNative(path: String, contextSize: Int): Long
    private external fun generateNative(modelPtr: Long, prompt: String): String
    private external fun freeModelNative(modelPtr: Long)
    
    fun load() { /* Calls native loader */ }
    fun generate(prompt: String): Flow<String> { /* Streams tokens */ }
    fun release() { /* Frees memory */ }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Unsupported Architecture**
  - *Trigger:* The device lacks 64-bit ARM support or required NEON instructions.
  - *Fallback:* Fails at initialization. App falls back completely to API-based execution (ENGINE_56_CLOUD_FALLBACK_ENGINE) or strict Zero-LLM modes.
- **NON-CRITICAL: Context Window Exceeded**
  - *Trigger:* User prompt + Memory exceeds the 2048/4096 token limit.
  - *Fallback:* Automatically truncates the oldest messages from the memory array before passing to the C++ runtime.
