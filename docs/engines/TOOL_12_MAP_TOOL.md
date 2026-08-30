# TOOL 12: MAP TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 36 (Map Engine) to start navigation.

**Working Model:**
- Handoff Tool (Leaves EUNICE UI and opens Google Maps).

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Output] --> B[Engine 36: Start Navigation]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 36 (Map Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class MapTool(private val mapEngine: MapEngine) : EuniceTool {
    override val name = "MapTool"
    override val description = "Start navigation to a destination."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "destination": {"type": "string"}
          },
          "required": ["destination"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        mapEngine.startNavigation(args.getString("destination"))
        return ExecutionResult.Success("Opening Maps.")
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Destination unresolvable**
  - *Fallback:* Handled by OS Maps App natively.
