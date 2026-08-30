# ENGINE 61: HEALTH ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Allows EUNICE to read steps, sleep, and heart rate data, providing proactive health summaries ("Sir, you only slept 4 hours, I have cancelled your morning workout").

**Working Model:**
- Integrates exclusively with Android `Health Connect` API.
- Pulls data passively in the morning for the Briefing.

## 2. System Design & Architecture
```mermaid
graph LR
    A[System 10 Morning Briefing] --> B[Health Engine]
    B --> C[Health Connect API]
    C --> D[Fetch SleepSessionRecord]
    C --> E[Fetch StepsRecord]
    D --> F[Inject into LLM Prompt]
    E --> F
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM) / System 10.**

**Outputs Sent To:**
- **Engine 01 (LLM):** Formatted health stats.

## 4. Implementation Logic & Code Structure
**Dependencies:** `androidx.health.connect:connect-client`.

**Core Interfaces (Kotlin):**
```kotlin
class HealthEngine(private val context: Context) {
    private val healthConnectClient = HealthConnectClient.getOrCreate(context)

    suspend fun getYesterdaySleep(): Duration {
        val request = ReadRecordsRequest(
            recordType = SleepSessionRecord::class,
            timeRangeFilter = TimeRangeFilter.between(yesterdayStart, todayStart)
        )
        val response = healthConnectClient.readRecords(request)
        // Calculate total sleep duration
        return Duration.ofHours(7) 
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Health Connect Not Installed**
  - *Trigger:* User is on an older Android device without the Health Connect APK.
  - *Fallback:* The `HealthConnectClient` initialization fails. The engine catches it and disables all health-related tools from the Tool Registry so the LLM knows it cannot answer health questions.
