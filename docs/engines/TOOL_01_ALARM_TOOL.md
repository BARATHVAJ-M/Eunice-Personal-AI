# TOOL 01: ALARM TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Alarm Tool is the JSON interface that Engine 01 (LLM) uses to trigger Engine 45 (Alarm Engine). It defines exactly what arguments the LLM needs to provide to set an alarm.

**Working Model:**
- Stateless definition class inside Engine 07 (Tool Registry).

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Outputs JSON] --> B[Tool Registry matches 'AlarmTool']
    B --> C[Validate 'hour' and 'minute' against schema]
    C --> D[Call Engine 45 AlarmEngine]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** JSON schema execution.

**Outputs Sent To:**
- **Engine 45 (Alarm Engine):** Method call.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class AlarmTool(private val alarmEngine: AlarmEngine) : EuniceTool {
    override val name = "AlarmTool"
    override val description = "Sets an alarm for a specific time."
    override val requiredPermissions = listOf<String>()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "hour": {"type": "integer", "description": "Hour in 24h format (0-23)"},
            "minute": {"type": "integer", "description": "Minute (0-59)"},
            "label": {"type": "string", "description": "Optional label"}
          },
          "required": ["hour", "minute"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val hour = args.getInt("hour")
        val min = args.getInt("minute")
        val label = args.optString("label", "EUNICE Alarm")
        
        val success = alarmEngine.setAlarm(hour, min, label)
        return if (success) ExecutionResult.Success("Alarm set for $hour:$min")
        else ExecutionResult.Failure("Failed to set alarm")
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Invalid Time Format**
  - *Trigger:* LLM provides `hour: 25`.
  - *Fallback:* Schema validation catches the integer out of bounds before calling the Engine, throwing a prompt back to the LLM to fix its math.
