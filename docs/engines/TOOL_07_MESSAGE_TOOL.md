# TOOL 07: MESSAGE TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 31 (Communication Engine) to send a text or WhatsApp message.

**Working Model:**
- MEDIUM RISK tool. Requires Voice Confirmation ("Shall I send this?").

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Specifies Message] --> B[Tool Registry]
    B --> C[Engine 14 Confirmation]
    C -->|Approved| D[Engine 31 routes to SMS/WhatsApp]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 31 (Communication Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class MessageTool(private val commEngine: CommunicationEngine) : EuniceTool {
    override val name = "MessageTool"
    override val description = "Sends a text message."
    override val requiredPermissions = listOf(android.Manifest.permission.SEND_SMS)

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "contactName": {"type": "string"},
            "message": {"type": "string"}
          },
          "required": ["contactName", "message"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        return commEngine.routeMessage(args.getString("contactName"), args.getString("message"))
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Empty Message**
  - *Trigger:* LLM tries to send an empty string.
  - *Fallback:* Fails validation instantly.
