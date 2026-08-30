# ENGINE 07: TOOL REGISTRY (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Tool Registry is the central nervous system for EUNICE's physical capabilities. It acts as a strict directory of every action EUNICE can perform on the device (e.g., `AlarmTool`, `MessageTool`, `AppTool`). 

**Working Model:**
- Operates as a stateless dictionary/manager class in memory.
- **CRITICAL OPTIMIZATION (LAZY LOADING):** Tools and Agents MUST NOT be instantiated on startup. The registry only holds lightweight String definitions (JSON schemas). Tool classes are instantiated via lazy loading/factories at the exact millisecond of execution and immediately garbage collected to save RAM.
- When an intent or the LLM selects a tool, the Registry instantiates the exact tool class and executes it.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 JSON Action] --> B{Tool Registry Router}
    C[Engine 06 Zero-LLM Intent] --> B
    B -->|Check Tool Name| D[Lookup Registry]
    D -->|Tool Found| E[Validate Input Schema]
    E -->|Valid| F[Execute Specific Tool Class]
    E -->|Invalid| G[Return Error to Engine 01 for Retry]
    F --> H[Return Execution Result (Success/Fail)]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** JSON payloads with `action` and `action_input`.
- **Engine 06 (Intent Router):** Direct object calls from regex matches.

**Outputs Sent To:**
- **System 05 (Device & App Control):** Passes the validated execution payload to the actual system controllers.
- **Engine 16 (Action Audit):** Logs exactly what tool was executed and by whom.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
interface EuniceTool {
    val name: String
    val description: String
    val requiredPermissions: List<String>
    
    // Returns a JSON schema of required arguments
    fun getInputSchema(): String 
    
    // Executes the actual device action
    suspend fun execute(args: JSONObject, context: Context): ExecutionResult
}

class ToolRegistry(private val appContext: Context) {
    // Stores lightweight factory lambdas, NOT instantiated objects
    private val toolProviders = mutableMapOf<String, () -> EuniceTool>()

    fun register(name: String, provider: () -> EuniceTool) { 
        toolProviders[name] = provider 
    }
    
    suspend fun executeAction(name: String, args: JSONObject): ExecutionResult {
        val toolProvider = toolProviders[name] ?: return ExecutionResult.Error("Tool not found")
        val tool = toolProvider() // Instantiate precisely when needed
        return tool.execute(args, appContext)
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Missing Permissions**
  - *Trigger:* LLM tries to run `CallTool` but EUNICE lacks `CALL_PHONE` permission.
  - *Fallback:* Execution aborts immediately. The Tool Registry throws a specific error back to Engine 01: "Permission Denied: Ask user to grant CALL_PHONE", prompting EUNICE to speak and request permission via System 11.
