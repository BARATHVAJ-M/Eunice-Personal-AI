# TOOL 05: REMINDER TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 39 (Reminder Engine) so the LLM can schedule delayed tasks.

**Working Model:**
- Write-only tool.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM specifies task and time] --> B[Tool Registry matches 'ReminderTool']
    B --> C[Pass to Engine 39]
    C --> D[Registers Task DB and Alarm Intent]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 39 (Reminder Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class ReminderTool(private val reminderEngine: ReminderEngine) : EuniceTool {
    override val name = "ReminderTool"
    override val description = "Set a reminder for a future time."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "task": {"type": "string", "description": "What to remind the user about"},
            "timestampMs": {"type": "integer", "description": "Exact unix epoch time in MS to trigger"}
          },
          "required": ["task", "timestampMs"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val task = args.getString("task")
        val time = args.getLong("timestampMs")
        
        return reminderEngine.setReminder(task, time)
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Past Timestamp**
  - *Trigger:* The LLM mathematically calculates a timestamp that is already in the past.
  - *Fallback:* Engine 39 detects `timestampMs < System.currentTimeMillis()`. It throws a `Failure("Time is in the past")` forcing the LLM to recalculate based on Engine 46 (Time Engine) context.
