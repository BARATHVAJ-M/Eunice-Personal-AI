# ENGINE 46: TIME ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Time Engine is a foundational utility. The LLM does not inherently know what time it is. This engine injects the current timestamp, day of the week, and timezone into the LLM's context window before every execution.

**Working Model:**
- Simple, stateless utility class.
- Can perform date-math ("What is 3 weeks from next Tuesday?") to assist the LLM.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Engine 01 about to run] --> B[Time Engine]
    B --> C[Fetch System.currentTimeMillis]
    B --> D[Format as 'Tuesday, Oct 12, 10:30 AM']
    C --> E[Inject into System Prompt Header]
    D --> E
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 01:** Requests time formatting.

**Outputs Sent To:**
- **Engine 01 (LLM):** Formatted strings.

## 4. Implementation Logic & Code Structure
**Dependencies:** `java.time` APIs.

**Core Interfaces (Kotlin):**
```kotlin
class TimeEngine {
    
    fun getCurrentContextString(): String {
        val current = LocalDateTime.now()
        val formatter = DateTimeFormatter.ofPattern("EEEE, MMMM dd, yyyy - hh:mm a")
        val tz = ZoneId.systemDefault().id
        
        return "Current Time: ${current.format(formatter)} | Timezone: $tz"
    }

    fun calculateFutureDate(days: Int): String {
        return LocalDateTime.now().plusDays(days.toLong()).toString()
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Timezone Shift**
  - *Trigger:* The user boards a flight and changes timezones.
  - *Fallback:* The engine relies entirely on `ZoneId.systemDefault()`, delegating the complex cellular-network timezone updates to the Android OS, ensuring EUNICE is always exactly in sync with the lockscreen clock.
