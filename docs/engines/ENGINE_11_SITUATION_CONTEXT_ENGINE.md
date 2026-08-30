# ENGINE 11: SITUATION / CONTEXT ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Situation Engine gives EUNICE spatial and device awareness. Before EUNICE speaks or executes an action, this engine provides the current "State of the World". It ensures EUNICE doesn't shout a reminder at maximum volume while you are in a quiet library or an active phone call.

**Working Model:**
- *Note on Naming: ENGINE 11 is the Situation/Context Engine, whereas SYSTEM 11 is the Security & Policy System. The "11" here refers to its position in the Engine registry, not a direct 1:1 mapping to System 11.*
- Passively polls device sensors and OS states (Time, Location, Audio Mode, Battery, Screen State).
- Caches these states in a tiny, volatile in-memory object (the `ContextFrame`).

## 2. System Design & Architecture
```mermaid
graph LR
    A[Sensors & OS] --> B[Situation Engine]
    B --> C{Build ContextFrame}
    C -->|isDriving = true| D
    C -->|isScreenOn = false| D
    C -->|ringerMode = SILENT| D
    C -->|batteryLevel = 15%| D
    D[ContextFrame Object] --> E[System 01 Orchestrator]
    D --> F[System 10 Proactive Engine]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Android OS:** `BatteryManager`, `AudioManager`, `TelephonyManager`, `LocationManager`.

**Outputs Sent To:**
- **Engine 01 (LLM):** Formats the `ContextFrame` into a text string injected into the top of the LLM prompt (e.g., "System Context: User is driving. Battery is low.").
- **System 10 (Proactive):** Used as a blocker (e.g., do not speak if `inCall == true`).

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
data class ContextFrame(
    val timestamp: Long,
    val isScreenOn: Boolean,
    val ringerMode: Int,
    val batteryPct: Int,
    val isCharging: Boolean,
    val inPhoneCall: Boolean,
    val connectedBluetoothDevice: String?,
    val location: String,
    val isDriving: Boolean,
    val activityType: String
)

class SituationEngine(private val context: Context) {
    fun getCurrentContext(): ContextFrame {
        val am = context.getSystemService(AudioManager::class.java)
        val bm = context.getSystemService(BatteryManager::class.java)
        val tm = context.getSystemService(TelephonyManager::class.java)
        
        return ContextFrame(
            timestamp = System.currentTimeMillis(),
            isScreenOn = isScreenAwake(),
            ringerMode = am.ringerMode,
            batteryPct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY),
            isCharging = bm.isCharging,
            inPhoneCall = tm.callState != TelephonyManager.CALL_STATE_IDLE,
            connectedBluetoothDevice = getActiveBluetooth(),
            location = "Unknown",
            isDriving = false,
            activityType = "Idle"
        )
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Sensor Timeout/Permission Denied**
  - *Trigger:* Location permission is revoked, causing a crash when querying `LocationManager`.
  - *Fallback:* Wrap every individual context pull in a `try/catch`. If location fails, the `ContextFrame` simply sets `location = "Unknown"`. EUNICE continues operating flawlessly without location data.
