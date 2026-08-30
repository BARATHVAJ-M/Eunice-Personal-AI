# TOOL 02: CALENDAR TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Allows the LLM to query the Calendar Engine (40) for upcoming events.

**Working Model:**
- Read-only Tool for retrieving context.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Outputs JSON] --> B[Tool Registry matches 'CalendarTool']
    B --> C[Call Engine 40]
    C --> D[Return List to LLM for reasoning]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 40 (Calendar Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class CalendarTool(private val calendarEngine: CalendarEngine) : EuniceTool {
    override val name = "CalendarTool"
    override val description = "Retrieves upcoming calendar events."
    override val requiredPermissions = listOf(android.Manifest.permission.READ_CALENDAR)

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "date": {"type": "string", "description": "Date to query in YYYY-MM-DD"}
          },
          "required": []
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val events = calendarEngine.getTodaysEvents()
        return ExecutionResult.Success(Gson().toJson(events))
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Empty Calendar**
  - *Trigger:* No events found.
  - *Fallback:* Returns an empty JSON array `[]`. The LLM naturally interprets this and tells the user: "You have no events scheduled."
