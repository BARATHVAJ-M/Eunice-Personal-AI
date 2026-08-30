# TOOL 03: WEATHER TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 47 (Weather Engine) to the LLM.

**Working Model:**
- Read-only context fetching tool.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM requests 'WeatherTool'] --> B[Call Engine 47]
    B --> C[Fetch Weather JSON]
    C --> D[Return to LLM]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 47 (Weather Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class WeatherTool(private val weatherEngine: WeatherEngine) : EuniceTool {
    override val name = "WeatherTool"
    override val description = "Fetches the current weather."
    override val requiredPermissions = listOf() // Location handled by LocationEngine separately

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {},
          "required": []
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val weatherJson = weatherEngine.getWeather()
        return ExecutionResult.Success(weatherJson)
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Network Exception**
  - *Trigger:* Phone has no Wi-Fi/Data.
  - *Fallback:* Throws `ExecutionResult.Failure("Network Error")`. LLM translates this to "I cannot check the weather while offline."
