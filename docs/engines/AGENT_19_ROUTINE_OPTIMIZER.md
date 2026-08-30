# AGENT 19: ROUTINE OPTIMIZER (Implementation Blueprint)

## 1. Core Purpose & Working Model
The ROUTINE OPTIMIZER is a specialized Tier 2/Tier 3 agent designed for a specific domain task. Analyzes the user's daily habits over a month and suggests automated routines (e.g., 'You always turn on DND at 10PM, should I do it automatically?').

**Working Model:**
- Runs asynchronously in a Coroutine worker.
- Executes multi-step logic (Chain of Thought).
- Fully integrated with the Android ecosystem to perform real actions.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Trigger Event] --> B[ROUTINE OPTIMIZER Process]
    B --> C[Validate Inputs & Context]
    C --> D[Execute Domain Logic]
    D --> E[Synthesize Final Output]
    E --> F[Return to Orchestrator]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 08 (Memory):** Triggers the agent execution with payload data.

**Outputs Sent To:**
- **Engine 14 (Confirmation):** Final result of the agent's autonomous workflow.

## 4. Implementation Logic & Code Structure
**Dependencies:** Local LLM Runtime (Engine 02) and relevant Android APIs.

**Core Interfaces (Kotlin):**
```kotlin
class RoutineOptimizerAgent(
    private val llm: LlmEngine,
    private val memoryDb: MemoryDatabaseEngine
) {
    suspend fun executeTask(payload: AgentPayload): AgentResult {
        // 1. Parse intent and context
        val context = memoryDb.getRelevantContext(payload.query)
        
        // 2. Perform specialized domain logic
        val specializedData = fetchDomainSpecificData()
        
        // 3. LLM synthesis
        val prompt = "Perform ROUTINE OPTIMIZER task on: $specializedData"
        val response = llm.generateSync(prompt)
        
        return AgentResult.Success(response)
    }
    
    private suspend fun fetchDomainSpecificData(): String {
        // Specialized logic for ROUTINE OPTIMIZER
        return "Executed domain logic for ROUTINE OPTIMIZER"
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Missing Permissions**
  - *Trigger:* The agent lacks the required Android permissions (e.g., Contacts, Storage).
  - *Fallback:* Immediately pauses execution, sends an Intent to System 13 (UI) prompting the user to grant the permission, then resumes.
- **NON-CRITICAL: Data Unavailable**
  - *Trigger:* The external API or data source returns empty.
  - *Fallback:* Gracefully returns an empty state message to the user rather than crashing or hallucinating.
