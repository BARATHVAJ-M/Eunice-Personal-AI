# TOOL 17: CAMERA TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Allows EUNICE to launch the native Camera App (Optionally taking a photo instantly if requested).

**Working Model:**
- Intent wrapper.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM: 'Take a picture'] --> B[CameraTool] --> C[Android Camera Intent]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01.**

**Outputs Sent To:**
- **Android OS.**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class CameraTool(private val context: Context) : EuniceTool {
    override val name = "CameraTool"
    override val description = "Open the camera."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return "{ \"type\": \"object\", \"properties\": {} }"
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val intent = Intent(MediaStore.ACTION_IMAGE_CAPTURE).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK
        }
        context.startActivity(intent)
        return ExecutionResult.Success("Camera opened.")
    }
}
```

## 5. Failure Cases & Fallbacks
- Handled natively by OS.
