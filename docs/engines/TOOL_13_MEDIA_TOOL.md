# TOOL 13: MEDIA TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 37 (Media Engine) for music control.

**Working Model:**
- Tier 1 fast-execute tool.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Intent Router matches 'Pause'] --> B[Execute MediaTool(PAUSE)]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 / Engine 06.**

**Outputs Sent To:**
- **Engine 37.**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class MediaTool(private val mediaEngine: MediaEngine) : EuniceTool {
    override val name = "MediaTool"
    override val description = "Control audio playback."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "command": {"type": "string", "enum": ["PLAY_PAUSE", "NEXT", "PREV"]}
          },
          "required": ["command"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val cmd = MediaCommand.valueOf(args.getString("command"))
        mediaEngine.sendTransportControl(cmd)
        return ExecutionResult.Success("Executed.")
    }
}
```

## 5. Failure Cases & Fallbacks
- Handled by Engine 37.
