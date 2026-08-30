# ENGINE 32: CALL ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Call Engine interfaces with the Android Telephony stack. It handles making outbound calls and reading call logs (detecting missed calls).

**Working Model:**
- Operates under strict Android permissions (`CALL_PHONE`, `READ_CALL_LOG`).
- Used by System 16 (Emergency Tracking) to count missed calls.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Engine 01 Action / Tier 1 Intent] --> B[Call Engine]
    B --> C{Check CALL_PHONE Permission}
    C -->|Granted| D[Fire ACTION_CALL Intent]
    C -->|Denied| E[Trigger Engine 12 Permission]
    
    F[Android CallLogProvider] --> B
    B --> G[Return Missed Call Count to System 10]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 31 (Communication Engine):** Requests to dial a number.
- **System 16 (Zero-LLM):** Requests to read recent call history.

**Outputs Sent To:**
- **Android OS:** `Intent(Intent.ACTION_CALL, Uri.parse("tel:$number"))`.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class CallEngine(private val context: Context) {
    
    fun dialNumber(phoneNumber: String): Boolean {
        // High Risk action - Should be verified by Engine 14
        val intent = Intent(Intent.ACTION_CALL).apply {
            data = Uri.parse("tel:$phoneNumber")
            flags = Intent.FLAG_ACTIVITY_NEW_TASK
        }
        context.startActivity(intent)
        return true
    }

    fun getMissedCallsCount(contactNumber: String, withinLastMinutes: Int): Int {
        val timeThreshold = System.currentTimeMillis() - (withinLastMinutes * 60 * 1000L)
        val selection = "${CallLog.Calls.NUMBER} = ? AND ${CallLog.Calls.TYPE} = ? AND ${CallLog.Calls.DATE} > ?"
        val selectionArgs = arrayOf(contactNumber, CallLog.Calls.MISSED_TYPE.toString(), timeThreshold.toString())
        
        var count = 0
        context.contentResolver.query(
            CallLog.Calls.CONTENT_URI, null, selection, selectionArgs, null
        )?.use { cursor ->
            count = cursor.count
        }
        return count
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: SIM Card Missing/No Service**
  - *Trigger:* Trying to dial without a cellular network.
  - *Fallback:* The engine queries `TelephonyManager.networkType` before dialing. If there is no service, it aborts immediately and tells the user: "Sir, there is no cellular network available to make this call."
