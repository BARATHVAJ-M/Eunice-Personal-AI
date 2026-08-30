# AGENT 04: CODE WRITER (Implementation Blueprint)

## 1. Core Purpose & Working Model
The CODE WRITER is the advanced Tier 3 programming agent. Unlike simple text-generation bots, this Agent physically writes, reads, and executes code directly on the tethered Lubuntu laptop (`SYSTEM 18`). It does this by outputting highly structured JSON-RPC payloads over the USB ADB connection.

**Working Model:**
- Runs asynchronously on the Android phone.
- Receives coding tasks via voice or text.
- Formats its LLM outputs strictly as `LUBUNTU_EXEC` JSON payloads.
- Sends payloads to the `opencode` backend running on the laptop via local HTTP requests over ADB reverse port forwarding.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User Request] --> B[CODE WRITER (Android)]
    B --> C{LLM Generates JSON Payload}
    C --> D[HTTP POST localhost:3000/execute]
    D -- USB ADB Reverse --> E[euniceServer.ts (Lubuntu)]
    E --> F[Workspace Execution]
    F -- Result/Error --> D
    D --> G{Analyze Result}
    G -- Success --> H[Done]
    G -- Error --> C
```

## 3. Communication Bridge & IPC Payloads
The Code Writer must instruct its internal LLM prompt (System Prompt) to NEVER output raw code formatting. It must ONLY output `LUBUNTU_EXEC` objects.

**Example LLM System Prompt Injection:**
`You are EUNICE. To interact with your console, you must output raw JSON in the following format: {"type": "LUBUNTU_EXEC", "command": "run_terminal", "args": {"cmd": "npm install"}}`

### Supported Payload Commands
- `run_terminal`: Runs bash commands on the laptop (args: `cmd`).
- `read_file`: Reads a file from `~/eunice/workspace` (args: `path`).
- `write_file`: Overwrites a file on the laptop (args: `path`, `content`).
- `delete_file`: Deletes a file on the laptop (args: `path`).

## 4. Implementation Logic & Code Structure
**Dependencies:** Android HttpClient (Ktor or Retrofit).

**Core Interfaces (Kotlin):**
```kotlin
class CodeWriterAgent(
    private val llm: LlmEngine,
    private val usbConsoleClient: ConsoleHttpClient
) {
    suspend fun executeTask(payload: AgentPayload): AgentResult {
        // 1. LLM synthesis focusing on JSON structure
        val systemPrompt = "You are the EUNICE coder. Output strictly as {\"type\": \"LUBUNTU_EXEC\", \"command\": \"<command>\", \"args\": {}}"
        val prompt = "$systemPrompt\n\nTask: ${payload.query}"
        
        val llmResponseString = llm.generateSync(prompt)
        
        // 2. Parse LLM JSON
        val execPayload = parseJsonToLubuntuExec(llmResponseString)
        if (execPayload == null) {
            return AgentResult.Error("LLM failed to output correct JSON format.")
        }
        
        // 3. Send payload over USB to Lubuntu
        // (ADB Reverse handles the port 3000 mapping seamlessly)
        val consoleResponse = usbConsoleClient.post("http://localhost:3000/execute", execPayload)
        
        // 4. Self-Healing Loop
        if (!consoleResponse.isSuccess) {
            // Re-feed the error back into the LLM
            return executeTask(AgentPayload(query = "Previous attempt failed with: ${consoleResponse.error}. Fix the code and try again."))
        }
        
        return AgentResult.Success("Task executed on Console successfully.")
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: USB Disconnected**
  - *Trigger:* The HTTP request to `localhost:3000` fails with `ConnectionRefused`.
  - *Fallback:* Agent automatically pauses, uses TTS to say "Sir, the console link is offline", and aborts code generation to save battery.
- **SECURITY BLOCK:**
  - *Trigger:* The Console UI returns a 403 Forbidden because the user clicked `[DENY]` on the red Confirmation Card.
  - *Fallback:* Agent logs the denial and aborts the task, acknowledging the user override.
