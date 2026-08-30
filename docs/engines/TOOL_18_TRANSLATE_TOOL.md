# TOOL 18: TRANSLATE TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 50 (Translation Engine) to the LLM.

**Working Model:**
- Synchronous translation query.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM: 'Translate X'] --> B[TranslateTool] --> C[Engine 50]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01.**

**Outputs Sent To:**
- **Engine 50.**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class TranslateTool(private val transEngine: TranslationEngine) : EuniceTool {
    override val name = "TranslateTool"
    override val description = "Translate text."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "text": {"type": "string"},
            "targetLang": {"type": "string", "description": "e.g., 'es' for Spanish"}
          },
          "required": ["text", "targetLang"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val result = transEngine.translate(args.getString("text"), args.getString("targetLang"))
        return ExecutionResult.Success(result)
    }
}
```

## 5. Failure Cases & Fallbacks
- Handled by Engine 50.
