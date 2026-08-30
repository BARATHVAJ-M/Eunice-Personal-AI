# ENGINE 19: MEMORY DATABASE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Memory Database is the structured relational storage for EUNICE. Unlike the Vector DB which stores abstract semantics, Engine 19 uses SQLite/Room to store exact structured data like To-Do lists, Calendar events, alarms, and the Action Audit log.

**Working Model:**
- Standard Android Room Database.
- Fast, exact querying.
- Handles automated Garbage Collection (deleting expired PRIORITY 1 memories at midnight).

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 18 Policy Output] --> B[Room Database DAO]
    B --> C[(SQLite Storage)]
    C -->|Nightly WorkManager| D{Garbage Collector}
    D -->|TTL Expired| E[Delete Row]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 18 (Policy Engine):** Data payloads to insert.

**Outputs Sent To:**
- **Engine 17 (Memory System):** Relational data fetched via SQL queries.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android Room.

**Core Interfaces (Kotlin):**
```kotlin
@Entity(tableName = "structured_memory")
data class StructuredMemory(
    @PrimaryKey(autoGenerate = true) val id: Int = 0,
    val type: String, // "TASK", "EVENT", "PREFERENCE"
    val contentJson: String,
    val expiresAt: Long
)

@Dao
interface MemoryDao {
    @Query("DELETE FROM structured_memory WHERE expiresAt > 0 AND expiresAt < :currentTime")
    fun runGarbageCollection(currentTime: Long)
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Database Corruption**
  - *Trigger:* Sudden power loss during a write corrupts the SQLite file.
  - *Fallback:* Room database throws a `SQLiteDatabaseCorruptException`. The engine catches this, deletes the DB file, and starts fresh. Critical permanent data should ideally be backed up securely to the user's Google Drive (if permission is granted).
