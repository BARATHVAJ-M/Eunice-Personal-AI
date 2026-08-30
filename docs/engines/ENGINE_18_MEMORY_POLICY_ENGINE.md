# ENGINE 18: MEMORY POLICY ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Memory Policy Engine decides *what* gets saved. Without this, the Vector Database would fill up with useless garbage like "What's the weather?". It enforces the 4-Tier Lifecycle defined in System 08.

**Working Model:**
- Analyzes the LLM output or user input.
- Categorizes it as PRIORITY 0 (Discard), 1 (24h TTL), 2 (Permanent), or 3 (Ask to save).

## 2. System Design & Architecture
```mermaid
graph TD
    A[Raw Chat Log] --> B{Memory Policy Engine (Mem0)}
    B -->|Trivial/Weather| C[Discard]
    B -->|Current Project| D[Tag TTL: 24 Hours]
    B -->|'I love pizza'| E[Tag TTL: Permanent]
    D --> F[Engine 19 SQLite / Engine 20 Vector]
    E --> F
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** Or a smaller, faster parsing model (System 02) specifically tasked with extracting JSON memory facts.

**Outputs Sent To:**
- **Engine 19 & 20:** The final formatted JSON object with an explicit Time-To-Live (TTL).

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
enum class MemoryPriority(val ttlMs: Long) {
    EPHEMERAL(0L),
    SHORT_TERM(86400000L), // 24 hours
    PERMANENT(-1L)
}

class MemoryPolicyEngine {
    fun evaluateFact(factText: String, isPreference: Boolean): MemoryPriority {
        if (factText.contains("weather") || factText.contains("time")) return MemoryPriority.EPHEMERAL
        if (isPreference) return MemoryPriority.PERMANENT
        return MemoryPriority.SHORT_TERM
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Misclassification**
  - *Trigger:* Engine marks a permanent fact as Ephemeral.
  - *Fallback:* The user can always explicitly command: "EUNICE, remember this permanently." This hardcoded Regex intent bypasses the Policy Engine and forces a PRIORITY 2 save.
