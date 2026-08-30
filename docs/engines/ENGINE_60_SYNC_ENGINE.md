# ENGINE 60: SYNC ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
If the user installs EUNICE on both their phone and their tablet, the Sync Engine ensures that the Memory Database and Preferences are identical across both devices.

**Working Model:**
- Operates over local Wi-Fi Direct or via an encrypted Google Drive Sync folder.
- Detects database changes, generates a Delta (differences only), and merges conflicts using timestamps.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 19 SQLite Update] --> B[Sync Engine]
    B --> C{Detect Network}
    C -->|Tablet on same Wi-Fi| D[P2P Wi-Fi Direct Transfer]
    C -->|Offline| E[Upload Delta to Drive Sync Folder]
    D --> F[Merge DB on Tablet]
    E --> F
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 19 (SQLite) / Engine 20 (Vector):** Triggers when data is added/modified.

**Outputs Sent To:**
- **Engine 19 / 20:** Instructs them to ingest the incoming delta updates.

## 4. Implementation Logic & Code Structure
**Dependencies:** `Nearby Connections API` (for local sync).

**Core Interfaces (Kotlin):**
```kotlin
class SyncEngine(private val context: Context) {
    
    fun broadcastDelta(deltaPayload: ByteArray) {
        // Find EUNICE instances on local network
        val options = DiscoveryOptions.Builder().setStrategy(Strategy.P2P_STAR).build()
        Nearby.getConnectionsClient(context)
            .startDiscovery("com.eunice.ai", endpointDiscoveryCallback, options)
    }
    
    fun mergeIncomingDelta(deltaPayload: ByteArray) {
        // Resolve conflicts: latest timestamp wins
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Conflict Resolution Loop**
  - *Trigger:* Both devices go offline, modify the same record, and then reconnect simultaneously.
  - *Fallback:* The engine enforces a strict `Last Write Wins` (LWW) policy based on the UTC timestamp of the record. No UI prompting is needed; it just overwrites the older change.
