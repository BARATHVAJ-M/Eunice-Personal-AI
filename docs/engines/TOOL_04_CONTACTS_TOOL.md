# TOOL 04: CONTACTS TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Allows the LLM to request specific phone numbers or email addresses before sending a message. Exposes Engine 48 (Contact Engine).

**Working Model:**
- Query tool to resolve names to data.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM requests 'ContactsTool' with query 'Mom'] --> B[Engine 48]
    B --> C[Return +15551234567]
    C --> D[Return to LLM]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 48 (Contact Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class ContactsTool(private val contactEngine: ContactEngine) : EuniceTool {
    override val name = "ContactsTool"
    override val description = "Look up a person's phone number or email."
    override val requiredPermissions = listOf(android.Manifest.permission.READ_CONTACTS)

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "name": {"type": "string", "description": "The name to look up"}
          },
          "required": ["name"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val name = args.getString("name")
        val results = contactEngine.findContact(name)
        
        return if (results.isNotEmpty()) ExecutionResult.Success(Gson().toJson(results))
        else ExecutionResult.Failure("Contact not found")
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Empty Query**
  - *Trigger:* LLM provides an empty string.
  - *Fallback:* Schema validation fails instantly without querying the OS.
