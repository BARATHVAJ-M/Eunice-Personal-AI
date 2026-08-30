# ENGINE 45: ALARM ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Alarm Engine provides a dedicated wrapper around Android's `AlarmClock` API. It allows EUNICE to set, cancel, and read alarms natively on the device, ensuring the user is woken up using the system clock rather than a custom background service.

**Working Model:**
- Operates in Tier 1 (Zero-LLM) when driven by exact Intent matches.
- Uses `Intent(AlarmClock.ACTION_SET_ALARM)`.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 06 Intent Router] --> B{Alarm Engine}
    A1[Engine 01 Tool Request] --> B
    B -->|Requires ACTION_SET_ALARM| C[Build Alarm Intent]
    C --> D[Add EXTRA_HOUR and EXTRA_MINUTES]
    D --> E[Add EXTRA_SKIP_UI = true]
    E --> F[Execute via Android Context]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 06 (Intent Router):** "Wake me up at 7 AM."
- **Engine 01 (LLM):** Complex parsed time strings.

**Outputs Sent To:**
- **Android OS:** `AlarmClock` Intents.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `android.provider.AlarmClock`.

**Core Interfaces (Kotlin):**
```kotlin
class AlarmEngine(private val context: Context) {
    
    fun setAlarm(hour: Int, minute: Int, label: String = "EUNICE"): Boolean {
        val intent = Intent(AlarmClock.ACTION_SET_ALARM).apply {
            putExtra(AlarmClock.EXTRA_HOUR, hour)
            putExtra(AlarmClock.EXTRA_MINUTES, minute)
            putExtra(AlarmClock.EXTRA_MESSAGE, label)
            putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            flags = Intent.FLAG_ACTIVITY_NEW_TASK
        }
        
        return try {
            context.startActivity(intent)
            true
        } catch (e: Exception) {
            false
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Alarm App Not Found**
  - *Trigger:* The user has uninstalled the default clock app and replaced it with a non-standard app that doesn't listen to OS Intents.
  - *Fallback:* Engine catches the `ActivityNotFoundException`. It falls back to Engine 39 (Reminder Engine) to schedule a standard notification-based alarm instead, while informing the user of the missing clock app.
