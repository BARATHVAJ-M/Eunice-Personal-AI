# TOOL 14: FILE TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 29 (File Management).

**Working Model:**
- HIGH RISK if operation is `DELETE`.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM specifies FileOperation] --> B[Tool Registry]
    B -->|If DELETE| C[Engine 14 Confirmation]
    C --> D[Engine 29 File Engine]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 29.**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class FileTool(private val fileEngine: FileManagementEngine) : EuniceTool {
    override val name = "FileTool"
    override val description = "Search or delete local files."
    override val requiredPermissions = listOf(android.Manifest.permission.READ_EXTERNAL_STORAGE)

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "operation": {"type": "string", "enum": ["SEARCH", "DELETE"]},
            "filePath": {"type": "string"}
          },
          "required": ["operation", "filePath"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        // ...
        return ExecutionResult.Success("Done")
    }
}
```

## 5. Failure Cases & Fallbacks
- Handled by Engine 29.
