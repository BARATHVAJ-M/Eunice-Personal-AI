# TOOL 10: SEARCH TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes a basic web search query for Engine 35 (Web Agent) or Engine 01 (LLM).

**Working Model:**
- API-driven HTTP fetch.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM calls SearchTool] --> B[Search API (Tavily)]
    B --> C[Return List of URLs and Snippets]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **External Web API.**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class SearchTool : EuniceTool {
    override val name = "SearchTool"
    override val description = "Perform a Google search."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "query": {"type": "string"}
          },
          "required": ["query"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        // Execute HTTP GET to search API
        val resultsJson = "{...}" 
        return ExecutionResult.Success(resultsJson)
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: API Rate Limit**
  - *Trigger:* Ran out of free Tavily API credits.
  - *Fallback:* Throws 429 Too Many Requests. Fallback to scraping a raw DuckDuckGo HTML page using Engine 34 if absolutely necessary.
