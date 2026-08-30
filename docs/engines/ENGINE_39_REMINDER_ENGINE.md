# ENGINE 39: REMINDER ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Reminder Engine handles time-based and location-based pings. It bridges the gap between System 08 (Memory - where the task is stored) and System 12 (Event/Background - which wakes EUNICE up).

**Working Model:**
- Takes natural language inputs parsed by the LLM ("Remind me to buy milk in 2 hours").
- Creates a structured record in the SQLite Task Database.
- Registers an exact OS alarm to wake EUNICE up to deliver the reminder.

## 2. System Design & Architecture
```mermaid
graph TD
    A[LLM Output: ReminderTool] --> B[Reminder Engine]
    B --> C[Save to System 08 SQLite Tasks]
    B --> D[Register AlarmManager PendingIntent]
    
    D -.->|Time Elapsed| E[System 12 BroadcastReceiver]
    E --> F[Trigger System 10 Proactive Engine]
    F --> G[TTS: 'Sir, it is time to buy milk.']
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** JSON payloads with exact timestamps.

**Outputs Sent To:**
- **System 08 (Memory DB):** To store the reminder text.
- **Android OS:** `AlarmManager` for precise wake-ups.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class ReminderEngine(private val context: Context, private val memoryDb: MemoryDao) {
    
    fun setReminder(taskText: String, triggerTimeMs: Long): ExecutionResult {
        // 1. Save to Database
        val taskId = memoryDb.insertTask(taskText, triggerTimeMs)
        
        // 2. Schedule OS Alarm
        val alarmManager = context.getSystemService(AlarmManager::class.java)
        val intent = Intent(context, EuniceEventReceiver::class.java).apply {
            action = "com.eunice.REMINDER_TRIGGER"
            putExtra("TASK_ID", taskId)
            putExtra("TASK_TEXT", taskText)
        }
        
        val pendingIntent = PendingIntent.getBroadcast(
            context, taskId, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        
        // Use Exact alarm for precision
        alarmManager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerTimeMs, pendingIntent)
        
        return ExecutionResult.Success("Reminder set.")
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Exact Alarm Permission Revoked**
  - *Trigger:* Android 12+ requires explicit user permission to use `setExactAndAllowWhileIdle`.
  - *Fallback:* If `AlarmManager.canScheduleExactAlarms()` is false, fallback to `setAndAllowWhileIdle()` (which allows Android to delay the alarm by up to 15 minutes to save battery) and alert the user that precision scheduling requires permission.
