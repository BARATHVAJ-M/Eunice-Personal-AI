# TOOL 08: CALL TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 32 (Call Engine) to initiate phone calls.

**Working Model:**
- HIGH RISK tool.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Output] --> B[Tool Registry matches 'CallTool']
    B --> C[Pass to Engine 32]
    C --> D[Fire ACTION_CALL Intent]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 32 (Call Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class CallTool(private val callEngine: CallEngine) : EuniceTool {
    override val name = "CallTool"
    override val description = "Make a phone call."
    override val requiredPermissions = listOf(android.Manifest.permission.CALL_PHONE)

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "phoneNumber": {"type": "string", "description": "Raw phone number with country code"}
          },
          "required": ["phoneNumber"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val success = callEngine.dialNumber(args.getString("phoneNumber"))
        return if (success) ExecutionResult.Success("Dialing...") else ExecutionResult.Failure("Failed")
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Non-Numeric Input**
  - *Trigger:* LLM passes the contact's name instead of the raw number.
  - *Fallback:* Schema validation fails because it doesn't match the regex for a phone number. LLM must use `ContactsTool` first.
