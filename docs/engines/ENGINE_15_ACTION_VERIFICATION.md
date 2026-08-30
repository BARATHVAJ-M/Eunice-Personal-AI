# ENGINE 15: ACTION VERIFICATION (Implementation Blueprint)

## 1. Core Purpose & Working Model
Executing a command isn't enough; EUNICE must verify it actually worked. If the LLM says "I set the alarm," but the Android OS threw a hidden error, the user will oversleep. The Action Verification Engine ensures truthfulness.

**Working Model:**
- Runs immediately after the Tool Registry executes a tool.
- Parses the explicit `ExecutionResult` returned by the tool.
- If it failed, it forces EUNICE to admit failure rather than lying.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Tool Registry Executes] --> B{Check Return Code}
    B -->|Result.SUCCESS| C[Report 'Done' to User]
    B -->|Result.PARTIAL| D[Report 'I did X, but Y failed']
    B -->|Result.FAILURE| E[Report Error & Pass to Engine 01 for Retry]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 07 (Tool Registry):** Receives the `ExecutionResult` object containing the outcome and raw OS logs.

**Outputs Sent To:**
- **Engine 04 (TTS):** Generates the final success/failure speech.
- **Engine 16 (Action History):** Logs the final verified state.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
sealed class ExecutionResult {
    data class Success(val message: String) : ExecutionResult()
    data class Failure(val error: String, val canRetry: Boolean) : ExecutionResult()
}

class ActionVerifier {
    fun verify(result: ExecutionResult) {
        when (result) {
            is ExecutionResult.Success -> tts.speak("Done, sir.")
            is ExecutionResult.Failure -> {
                Log.e("EUNICE", "Action Failed: ${result.error}")
                tts.speak("I encountered an error trying to do that.")
                if (result.canRetry) escalateToLLMForRetry()
            }
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: False Positive from OS**
  - *Trigger:* A third-party API returns "200 OK" but the action actually failed internally.
  - *Fallback:* EUNICE cannot fix external API lies natively. However, the Action History (Engine 16) logs the exact JSON returned, allowing the user to debug via the UI if necessary.
