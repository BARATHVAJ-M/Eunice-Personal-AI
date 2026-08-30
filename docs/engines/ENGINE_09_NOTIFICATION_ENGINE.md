# ENGINE 09: NOTIFICATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Notification Engine is a massive source of context for EUNICE. It intercepts, parses, and logs every single notification the phone receives in real-time. 

**Working Model:**
- Runs in a continuous background `NotificationListenerService`.
- Parses out the Sender, App Name, Body Text, and Time.
- **CRITICAL OPTIMIZATION (DEBOUNCING/BATCHING):** To prevent constant CPU wake-ups and SQLite writes during notification storms (e.g., active group chats), incoming notifications are held in a lightweight memory array. The array is flushed to the SQLite DB every 5 minutes, UNLESS Engine 10 flags an immediate `EMERGENCY`.
- Cleans and deduplicates the noise (e.g., stopping WhatsApp "Checking for new messages" banners from being logged).

## 2. System Design & Architecture
```mermaid
graph TD
    A[Android OS System UI] -->|Posts Notification| B[EuniceNotificationListener]
    B --> C{Deduplication & Spam Filter}
    C -->|Spam| D[Discard]
    C -->|Valid| E[Extract App, Title, Text]
    E --> F[Engine 10: Attention/Priority Engine]
    E --> G[System 08: SQLite Memory Log]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Android OS:** `StatusBarNotification` objects via standard OS broadcast.

**Outputs Sent To:**
- **Engine 10 (Priority Engine):** Triggers immediate triage to see if the notification is an emergency.
- **System 08 (Memory):** Silently logs the text for end-of-day summaries without waking the LLM.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `NotificationListenerService`.

**Core Interfaces (Kotlin):**
```kotlin
class EuniceNotificationListener : NotificationListenerService() {
    private val notificationBuffer = mutableListOf<NotificationPayload>()
    private var lastFlushTime = System.currentTimeMillis()

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val packageName = sbn.packageName
        if (packageName == "com.eunice.ai") return // Anti-loop
        
        val extras = sbn.notification.extras
        val payload = NotificationPayload(
            packageName,
            extras.getString("android.title") ?: "",
            extras.getCharSequence("android.text")?.toString() ?: "",
            System.currentTimeMillis()
        )
        
        // 1. Instantly pass to Tier 1 Priority Engine to check for EMERGENCY
        val isEmergency = PriorityEngine.evaluate(payload) == PriorityLevel.EMERGENCY
        
        // 2. Batch write to DB (Debouncing to save CPU/Battery)
        notificationBuffer.add(payload)
        if (isEmergency || System.currentTimeMillis() - lastFlushTime > 300000) {
            Database.flush(notificationBuffer)
            notificationBuffer.clear()
            lastFlushTime = System.currentTimeMillis()
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Service Killed by OS**
  - *Trigger:* Android system kills the NotificationListener due to extreme RAM pressure.
  - *Fallback:* Android typically auto-restarts this specific service class. If not, System 13 (UI) will detect the broken binder connection and flash a warning requesting the user toggle the permission off/on in settings.
- **NON-CRITICAL: Infinite Loop / Feedback**
  - *Trigger:* EUNICE posts a notification, which the listener intercepts, causing EUNICE to react to himself infinitely.
  - *Fallback:* Hardcoded blacklist `if (packageName == "com.eunice.ai") return` completely blocks self-ingestion.

## 6. Handoff Contract
- **Input Data Type:** `android.service.notification.StatusBarNotification` from Android OS.
- **Output Data Type:** Cleaned `NotificationPayload` data class.
- **Calling Sequence:**
  1. Engine 09 intercepts OS notification.
  2. Engine 09 synchronously calls Engine 10 (`PriorityEngine.evaluate(payload)`).
  3. If not an EMERGENCY, Engine 09 holds payload in buffer and writes to System 08 SQLite DB every 5 minutes.
