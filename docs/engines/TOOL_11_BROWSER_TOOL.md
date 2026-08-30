# TOOL 11: BROWSER TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 34 (Browser) to fetch specific webpage content.

**Working Model:**
- Read-only tool.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM specifies URL] --> B[Tool Registry matches 'BrowserTool']
    B --> C[Pass to Engine 34]
    C --> D[Return raw text]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 34 (Browser Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class BrowserTool(private val browserEngine: BrowserEngine) : EuniceTool {
    override val name = "BrowserTool"
    override val description = "Fetch text content from a specific URL."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "url": {"type": "string", "format": "uri"}
          },
          "required": ["url"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val text = browserEngine.fetchArticleText(args.getString("url"))
        return ExecutionResult.Success(text)
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Invalid URL format**
  - *Fallback:* Schema validation fails before execution.
