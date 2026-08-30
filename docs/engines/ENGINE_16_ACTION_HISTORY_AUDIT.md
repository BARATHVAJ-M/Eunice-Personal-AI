# ENGINE 16: ACTION HISTORY / AUDIT (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Action History Engine is EUNICE's accountability ledger. Every time EUNICE takes an action (modifies a file, sends a message, connects to a network), it logs the event. This prevents rogue AI behavior and allows the user to ask, "EUNICE, what did you just do?"

**Working Model:**
- Operates as a background SQLite logger.
- Keeps a rolling 30-day window of executed tools, required permissions, and LLM reasoning trace.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Action Verifier Engine 15] -->|Verified Payload| B[SQLite Audit Database]
    B -->|Store: Timestamp| C[(Local DB)]
    B -->|Store: Tool Name| C
    B -->|Store: Output JSON| C
    
    D[User Queries 'What did you do?'] --> E[Retrieve from Audit DB]
    E --> F[Inject into LLM Prompt]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 15 (Action Verification):** The verified result of an action.

**Outputs Sent To:**
- **System 08 (Memory):** For long-term querying.
- **System 13 (UI):** For displaying the "Activity Log" in the app.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
@Entity(tableName = "action_audit_log")
data class AuditRecord(
    @PrimaryKey(autoGenerate = true) val id: Int = 0,
    val timestamp: Long = System.currentTimeMillis(),
    val toolName: String,
    val payloadArgs: String,
    val success: Boolean,
    val userConfirmed: Boolean
)

class ActionAuditDao {
    @Insert
    fun logAction(record: AuditRecord)
    
    @Query("SELECT * FROM action_audit_log ORDER BY timestamp DESC LIMIT 10")
    fun getRecentActions(): List<AuditRecord>
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Database Bloat**
  - *Trigger:* EUNICE executes thousands of minor actions (e.g., checking battery), filling up device storage over months.
  - *Fallback:* A background WorkManager job runs every week to prune audit logs older than 30 days, ensuring the database never exceeds 50MB.
