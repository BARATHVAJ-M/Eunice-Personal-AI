# TOOL 09: APP LAUNCH TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 38 (App Control) to allow opening third-party apps.

**Working Model:**
- LOW RISK tool. Executes instantly.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM requests 'LaunchApp'] --> B[Engine 38]
    B --> C[Query PackageManager]
    C --> D[Start Activity Intent]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM).**

**Outputs Sent To:**
- **Engine 38 (App Control Engine).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class AppLaunchTool(private val appEngine: AppControlEngine) : EuniceTool {
    override val name = "AppLaunchTool"
    override val description = "Open an installed application."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "appName": {"type": "string"}
          },
          "required": ["appName"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        return appEngine.openApp(args.getString("appName"))
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Unknown App**
  - *Trigger:* LLM hallucinates an app name.
  - *Fallback:* `AppControlEngine` returns a Failure. The LLM tells the user: "I cannot find an app by that name installed on this device."
