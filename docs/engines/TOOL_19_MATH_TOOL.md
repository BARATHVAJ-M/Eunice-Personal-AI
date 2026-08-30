# TOOL 19: MATH TOOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
Exposes Engine 51 (Math Engine) for exact calculations.

**Working Model:**
- Evaluates string expressions.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM specifies equation] --> B[MathTool] --> C[Engine 51]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01.**

**Outputs Sent To:**
- **Engine 51.**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class MathTool(private val mathEngine: MathEngine) : EuniceTool {
    override val name = "MathTool"
    override val description = "Evaluate a math expression."
    override val requiredPermissions = listOf()

    override fun getInputSchema(): String {
        return """
        {
          "type": "object",
          "properties": {
            "equation": {"type": "string", "description": "e.g., '25 * 4'"}
          },
          "required": ["equation"]
        }
        """.trimIndent()
    }

    override suspend fun execute(args: JSONObject, context: Context): ExecutionResult {
        val result = mathEngine.evaluate(args.getString("equation"))
        return ExecutionResult.Success(result.toString())
    }
}
```

## 5. Failure Cases & Fallbacks
- Handled by Engine 51.
