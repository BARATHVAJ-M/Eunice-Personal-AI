# ENGINE 40: CALENDAR ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Calendar Engine interacts with the device's native calendar provider. It allows EUNICE to check availability, read upcoming events for the Morning Briefing, and schedule new meetings.

**Working Model:**
- Operates via the Android `CalendarContract` ContentProvider.
- Stateless execution, queries are made strictly on demand to save memory.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 specifies 'CalendarAction'] --> B{Calendar Engine}
    B -->|Check READ_CALENDAR Permission| C[Query ContentResolver]
    C --> D[Parse Events for Today]
    D --> E[Return List of JSON Events]
    E --> F[Inject into LLM Prompt]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 10 (Proactive):** During the Cold-Start Morning greeting, it requests the day's schedule.
- **Engine 01 (LLM):** "What do I have tomorrow?"

**Outputs Sent To:**
- **Android OS:** Content Provider queries/inserts.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class CalendarEngine(private val context: Context) {
    
    fun getTodaysEvents(): List<CalendarEvent> {
        val events = mutableListOf<CalendarEvent>()
        val projection = arrayOf(CalendarContract.Events.TITLE, CalendarContract.Events.DTSTART)
        
        // Define today's time range
        val startMillis = System.currentTimeMillis()
        val endMillis = startMillis + (1000 * 60 * 60 * 24) // +24 hours
        
        val selection = "${CalendarContract.Events.DTSTART} >= ? AND ${CalendarContract.Events.DTSTART} <= ?"
        val selectionArgs = arrayOf(startMillis.toString(), endMillis.toString())

        context.contentResolver.query(
            CalendarContract.Events.CONTENT_URI, projection, selection, selectionArgs, "${CalendarContract.Events.DTSTART} ASC"
        )?.use { cursor ->
            while (cursor.moveToNext()) {
                events.add(CalendarEvent(cursor.getString(0), cursor.getLong(1)))
            }
        }
        return events
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Multiple Calendars**
  - *Trigger:* The user has 5 different Google accounts synced, resulting in duplicate or hidden events.
  - *Fallback:* The engine must explicitly query the `CalendarContract.Calendars` table first to only pull events from calendars where `VISIBLE = 1` and `SYNC_EVENTS = 1` to prevent confusing the LLM with background system calendars.
