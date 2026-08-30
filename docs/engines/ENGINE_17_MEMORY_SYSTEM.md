# ENGINE 17: MEMORY SYSTEM (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Memory System acts as the high-level manager that aggregates different types of EUNICE's memory. It sits above the databases and policy engines, orchestrating the retrieval of context based on the user's current situation.

**Working Model:**
- Aggregates Short-Term (current session), Episodic (events), Preference (user likes), Task (pending items), and Semantic (knowledge).
- Passes raw strings to Engine 21 (Embeddings) for vector search when required.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User Query] --> B{Memory System Router}
    B --> C[Fetch Short-Term (Session Cache)]
    B --> D[Fetch Tasks (SQLite)]
    B --> E[Fetch Semantic/Preference (Vector DB)]
    C --> F[Aggregate Context Block]
    D --> F
    E --> F
    F --> G[Engine 01 - LLM Prompt]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 01:** Requests historical context before executing a prompt.

**Outputs Sent To:**
- **Engine 01 (LLM):** Injects the retrieved context block into the system prompt.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class MemorySystem(
    private val shortTermCache: LruCache<String, String>,
    private val taskDb: SQLiteDatabase,
    private val vectorDb: VectorDatabaseEngine
) {
    fun buildContextForQuery(query: String): String {
        val recent = shortTermCache.get("recent_conversation")
        val relevantFacts = vectorDb.searchSimilar(query)
        
        return """
            [Recent Context]: $recent
            [Relevant Memory]: $relevantFacts
        """.trimIndent()
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Context Window Overflow**
  - *Trigger:* The aggregated memory block exceeds the LLM's token limit.
  - *Fallback:* Automatically drop the Semantic Memory first, keeping Short-Term and Task memory, as immediate context is usually more vital than historical preferences.
