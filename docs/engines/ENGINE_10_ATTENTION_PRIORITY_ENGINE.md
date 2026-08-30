# ENGINE 10: ATTENTION / PRIORITY ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
This is the "Emergency Filter". When the Notification Engine (09) ingests a message, the Attention Engine decides *how* EUNICE should react. It determines if the message is spam, normal, or a critical emergency that requires breaking through Do Not Disturb (DND) modes.

**Working Model:**
- Operates strictly in **Tier 1 (Zero-LLM)** to prevent battery drain.
- Uses Regex arrays and App Blacklists/Whitelists to categorize urgency instantly.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Notification Payload] --> B{App Blacklist Check}
    B -->|Instagram/Games| C[PRIORITY: IGNORE]
    B -->|Messaging/Email| D{Regex Keyword Scan}
    D -->|Contains 'Urgent/Help'| E[PRIORITY: EMERGENCY]
    D -->|No urgent keywords| F{Whitelist Check}
    F -->|Sender is 'Mom/Boss'| G[PRIORITY: IMPORTANT]
    F -->|Unknown| H[PRIORITY: NORMAL]
    
    E --> I[Trigger Voice Over-ride]
    G --> J[Store in Short-Term Queue]
    H --> K[Silent SQLite Logging]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 09 (Notification Engine):** Standardized text payloads.

**Outputs Sent To:**
- **System 10 (Proactive Executer):** If `EMERGENCY`, tells EUNICE to speak immediately.
- **System 08 (Memory):** If `NORMAL`, sends to the silent background database.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
enum class PriorityLevel { IGNORE, NORMAL, IMPORTANT, EMERGENCY }

class PriorityEngine {
    private val spamApps = listOf("com.instagram.android", "com.zhiliaoapp.musically")
    private val emergencyKeywords = listOf("urgent", "emergency", "help", "hospital", "asap")

    fun evaluate(payload: NotificationPayload): PriorityLevel {
        if (spamApps.contains(payload.packageName)) return PriorityLevel.IGNORE
        
        val text = payload.text.lowercase()
        if (emergencyKeywords.any { text.contains(it) }) {
            return PriorityLevel.EMERGENCY
        }
        
        return PriorityLevel.NORMAL
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Missed Emergency (False Negative)**
  - *Trigger:* User sends "emrgcy plss" (heavy typos). Regex fails to match.
  - *Fallback:* If the missed message triggers multiple rapid follow-up notifications (e.g., 4 messages in 1 minute from the same sender), the `EmergencyCallTracker` (System 16) kicks in and dynamically upgrades the priority to `EMERGENCY` based on volume, regardless of typos.

## 6. Handoff Contract
- **Input Data Type:** Cleaned `NotificationPayload` from Engine 09.
- **Output Data Type:** `PriorityLevel` enum (`IGNORE`, `NORMAL`, `IMPORTANT`, `EMERGENCY`).
- **Calling Sequence:**
  1. Synchronously invoked by Engine 09 per notification.
  2. Returns priority.
  3. If EMERGENCY, triggers `EventBus.publish(EmergencyNotificationEvent(payload))` for System 10 Proactive Executer to instantly speak.
