# TOOL 06: EMAIL TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 30 (Email Engine) to the LLM for drafting and sending emails.

**Working Model:**
- HIGH RISK tool. Triggers Engine 14 (Confirmation) automatically.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Outputs JSON] --> B[Tool Registry matches 'EmailTool']
    B --> C[Pass Payload to Engine 14]
    C -->|Approved| D[Engine 30 executes HTTP Send]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 14 (Confirmation).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class EmailTool(private val emailEngine: EmailEngine) : EuniceTool {
    override val name = "EmailTool"
    override val description = "Draft and send an email."
    override val requiredPermissions = listOf() // OAuth handles auth

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "toAddress": {"type": "string", "format": "email"},
            "subject": {"type": "string"},
            "body": {"type": "string"}
          },
          "required": ["toAddress", "subject", "body"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        // High Risk execution happens inside Tool Registry wrapper before this is called
        val success = emailEngine.sendEmail(
            args.getString("toAddress"),
            args.getString("subject"),
            args.getString("body")
        )
        return if (success) ExecutionResult.Success("Email Sent") else ExecutionResult.Failure("Send Failed")
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Invalid Email Format**
  - *Trigger:* LLM provides "Mom" instead of "mom@example.com".
  - *Fallback:* Schema validation throws a regex failure. LLM is forced to use `ContactsTool` first to find the real email address.
