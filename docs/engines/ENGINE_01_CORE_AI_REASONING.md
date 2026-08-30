# ENGINE 01: CORE AI & REASONING (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Core AI & Reasoning Engine is the primary "brain" of EUNICE (Tier 3). When deterministic rules (Tier 1) and small scripts (Tier 2) fail to handle a complex user request, the input is escalated here. 
Its primary purpose is to parse ambiguous natural language, maintain multi-turn conversational context, formulate logical plans, and determine which external Tools or Agents need to be executed to fulfill the user's intent. 

**Working Model:**
- Operates primarily on highly quantized, lightweight local models (e.g., Gemma-3-1B/4B or Qwen 1.5B).
- **CRITICAL PERSONALITY:** Must act as the user's "best of best friends." Always maintains a highly friendly, empathetic, and supportive persona. Explicitly avoids and rejects violence.
- **CRITICAL SECURITY:** Explicitly forbidden from asking the user for passwords, and forbidden from saving personal passwords in any memory or log.
- It does NOT execute commands itself. Instead, it generates structured JSON responses that tell the `Tool Registry` what to execute.
- It is instantiated strictly on-demand. When idle, the engine is completely unloaded from device RAM to conserve battery.

## 2. System Design & Architecture
The engine operates through a strict pipeline known as the **ReAct (Reasoning and Acting)** loop.

```mermaid
graph TD
    A[Raw User Input] --> B(Prompt Injector)
    B --> C{Context Window Builder}
    C -->|Pulls from System 08| D[Short-Term Memory]
    C -->|Pulls from System 07| E[Device Context]
    C --> F[LLM Inference Engine]
    F --> G{Output Parser}
    G -->|Conversational| H[Engine 04 TTS Output]
    G -->|Action Required| I[Engine 06 Intent Router]
```

**State Machine:**
1. `STATE_IDLE`: Model is unloaded.
2. `STATE_WAKING`: Loading weights into RAM via System 15 (Native C++ Engine).
3. `STATE_INFERENCE`: Token generation active.
4. `STATE_COOLDOWN`: Waits 30 seconds after last prompt before returning to `STATE_IDLE`.

## 3. Connections & Inter-Process Communication (IPC)
The Core AI Engine communicates entirely via Android Binder/AIDL interfaces (System 14).

**Inputs Received From:**
- **System 01 (Core Orchestrator):** Sends the sanitized user prompt.
- **System 07 (Context):** Sends the environmental state (e.g., `isDriving = true`).
- **System 08 (Memory):** Injects the RAG vector search results.

**Outputs Sent To:**
- **System 06 (Intent Router):** Receives the structured action JSON.
- **System 13 (UI):** Streams Markdown-formatted conversational text for the chat interface.

**Expected Payload JSON Schema (Input to LLM):**
```json
{
  "system_prompt": "You are EUNICE, my best friend. Be friendly, highly supportive, and non-violent. NEVER ask for or save passwords. Context: Time is 10:00 AM, User is at Home.",
  "tools_available": ["AlarmTool", "SearchTool"],
  "user_query": "Wake me up in 30 minutes."
}
```

**Expected Payload JSON Schema (Output from LLM):**
```json
{
  "thought": "The user wants to be woken up in 30 minutes. Current time is 10:00 AM. I need to set an alarm for 10:30 AM.",
  "action": "AlarmTool",
  "action_input": {"time": "10:30 AM"}
}
```

## 4. Implementation Logic & Code Structure
To implement this engine natively on Android, we abstract the LLM runtime so it can be swapped depending on hardware capabilities.

**Core Interfaces (Kotlin):**
```kotlin
interface LlmEngine {
    suspend fun loadModel(modelPath: String): Boolean
    suspend fun generateResponse(prompt: String, context: LlmContext): Flow<String>
    fun unloadModel()
}
```

**Key Implementation Requirements:**
- **Runtime:** Use `llama.cpp` compiled via JNI for the highest CPU/GPU performance on Snapdragon chips. 
- **Prompt Formatting:** Must strictly adhere to the specific ChatML or instruction template required by the chosen model (e.g., `<|im_start|>user\n...<|im_end|>`).
- **Tool Calling Hook:** Implement a grammar-constrained sampler (e.g., GBNF) to force the LLM to *only* output valid JSON when selecting tools, preventing hallucinated formatting errors.

## 5. Failure Cases & Fallbacks

- **CRITICAL FAILURE: OOM (Out of Memory)**
  - *Trigger:* Android OS tries to kill EUNICE because the 4B model uses too much RAM.
  - *Fallback:* Immediately catch the `TrimMemory` warning, abort the LLM execution, and fallback to **Engine 06 / Zero-LLM Routing** to attempt a rule-based response.

- **NON-CRITICAL: Hallucinated Tool Call**
  - *Trigger:* LLM outputs `{"action": "MakeCoffeeTool"}` which does not exist in the Registry.
  - *Fallback:* The Output Parser catches the error, re-injects the error message back into the prompt (`Error: MakeCoffeeTool not found. Try again.`), and forces the LLM to regenerate up to a maximum of 3 retries.

- **NON-CRITICAL: Thermal Throttling**
  - *Trigger:* Device battery hits 39°C during heavy generation.
  - *Fallback:* System limits the LLM to output a maximum of 50 tokens and disables continuous listening.
