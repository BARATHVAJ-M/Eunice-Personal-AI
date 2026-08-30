# ENGINE 64: ROUTINE ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Executes chained sequences of tools based on a single trigger. (e.g., Trigger: "Goodnight". Actions: Turn off lights, set alarm for 7 AM, mute phone, play sleep sounds).

**Working Model:**
- Operates in Tier 1.
- Looks up a predefined JSON array of actions and feeds them into the Tool Registry sequentially.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User says 'Goodnight'] --> B[Intent Router]
    B --> C{Routine Engine}
    C --> D[Tool: SmartHome 'Lights Off']
    C --> E[Tool: DeviceState 'Mute']
    C --> F[Tool: Alarm 'Set 7 AM']
    D --> G[Execute All Sequentially]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 06 (Intent Router) or System 12 (Time-based triggers).**

**Outputs Sent To:**
- **Engine 07 (Tool Registry).**

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
data class Routine(val name: String, val actions: List<RoutineAction>)
data class RoutineAction(val toolName: String, val toolArgs: JSONObject)

class RoutineEngine(private val toolRegistry: ToolRegistry) {
    
    suspend fun executeRoutine(routineName: String) {
        val routine = loadRoutineFromDb(routineName) ?: return
        
        for (action in routine.actions) {
            toolRegistry.executeAction(action.toolName, action.toolArgs)
            delay(500) // Small delay between OS actions for stability
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Mid-Routine Failure**
  - *Trigger:* Lights turn off, but the Alarm app crashes, halting the routine.
  - *Fallback:* The Routine Engine catches the `ExecutionResult.Failure` from the Tool Registry, logs the error, and immediately proceeds to the next action in the list. It does not abort the entire sequence. At the end, it reports: "Routine complete, but the alarm failed to set."
