SYSTEM 04: PERSONAL ORGANIZATION SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Personal Organization System manages the user's scheduled activities, time-based triggers, structural tasks, calendar events, and notes. It acts as a local persistent data hub and exact scheduling engine.Crucially, System 04 does not decide how or when to interrupt the user—it simply manages persistent storage, registers precise hardware alarms with the Android OS kernel, and forwards fired alerts to System 10 (Attention System) for context-aware delivery.Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │               COMMAND FROM SYSTEM 01 (CORE)              │
                               │  [Create Reminder] [Fetch Calendar] [Save Note] [Task]    │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │
                                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 04. PERSONAL ORGANIZATION SYSTEM                                                                                       │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. TIME RESOLUTION & RRULE ENGINE                                                                              │   │
│   │    - Validates parsed timestamps (ISO-8601) and converts relative schedules into Epoch milliseconds.          │   │
│   │    - Expands RFC-5545 Recurrence Rules (e.g., "every weekday at 9 AM") into exact trigger dates.                │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│         ┌─────────────────────────┼─────────────────────────┬─────────────────────────┐                                │
│         ▼                         ▼                         ▼                         ▼                                │
│ ┌───────────────┐         ┌───────────────┐         ┌───────────────┐         ┌───────────────┐                        │
│ │ ALARM &       │         │ CALENDAR      │         │ TASK          │         │ NOTE          │                        │
│ │ REMINDER      │         │ PROVIDER      │         │ MANAGEMENT    │         │ KNOWLEDGE     │                        │
│ │ SCHEDULER     │         │ REPOSITORY    │         │ REPOSITORY    │         │ STORE         │                        │
│ ├───────────────┤         ├───────────────┤         ├───────────────┤         ├───────────────┤                        │
│ │ AlarmManager  │         │ Content-      │         │ Room Database │         │ Room + FTS4   │                        │
│ │ System API    │         │ Resolver API  │         │ (Encrypted)   │         │ (Full-Text)   │                        │
│ └───────┬───────┘         └───────┬───────┘         └───────┬───────┘         └───────┬───────┘                        │
│         │                         │                         │                         │                                │
│         ▼                         ▼                         ▼                         ▼                                │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. PERSISTENCE & HARDWARE SCHEDULING LAYER                                                                     │   │
│   │    - Room DB (SQLCipher Encrypted): Stores internal tasks, notes, reminders, and history.                     │   │
│   │    - AlarmManager: Invokes `setExactAndAllowWhileIdle()` to wake device CPU even in deep Doze mode.             │   │
│   │    - CalendarContract: Reads/writes directly to native Android Calendar provider (Google/Device Calendar).  │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Alarm / Scheduled Trigger Fires
                                    ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 04. PERSONAL ORGANIZATION SYSTEM (DISPATCH)                                                                            │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. SCHEDULED EVENT DISPATCHER                                                                                  │   │
│   │    - Broadcasts fired payload to System 10 (Attention System) to evaluate whether to speak via TTS,            │   │
│   │      display a subtle HUD notification, or hold until a meeting finishes.                                      │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
II. Android System Hooks & API MatrixAndroid provides native provider contracts for calendars and system clock services for exact timing, while custom app data relies on encrypted local persistence.ComponentAndroid Primary API / StorageRequired PermissionsExecution / Persistence StrategyExact Alarms & RemindersAlarmManagerSCHEDULE_EXACT_ALARM, USE_EXACT_ALARM, RECEIVE_BOOT_COMPLETEDCalls setExactAndAllowWhileIdle() pointing to a PendingIntent broadcast.System AlarmsAlarmClock Intentcom.android.alarm.permission.SET_ALARMFires AlarmClock.ACTION_SET_ALARM to set native system clock alarms.Device CalendarContentResolver (CalendarContract)READ_CALENDAR, WRITE_CALENDARDirect CRUD queries against CalendarContract.Events and CalendarContract.Instances.Tasks & To-DosRoom DB + Encrypted SQLCipherNone (App-scoped storage)Local relational persistence with completion state tracking and priority scoring.Personal NotesRoom DB + FTS4 (Full-Text Search)None (App-scoped storage)Encrypted text storage indexed via SQLite FTS4 virtual tables for fast retrieval.III. Core Responsibilities & Mechanics1. Decoupling Scheduling from Interruption LogicA common flaw in assistant architectures is triggering loud audio as soon as a timer or reminder expires. In EUNICE, when an AlarmManager exact alarm fires, System 04's BroadcastReceiver intercepts it, marks the reminder status as TRIGGERED in the database, and wraps the payload into an event sent to System 10 (Attention Engine). System 10 checks device state (e.g., if the user is on an active phone call or in a meeting) and decides whether to output voice instantly or queue the notification.2. Native Calendar Provider SynchronizationInstead of maintaining an isolated calendar database, System 04 interfaces directly with Android's CalendarContract. This ensures that any event created by EUNICE instantly reflects in Google Calendar, Outlook, or device calendar apps, and vice versa.3. Handling Device Reboots (ACTION_BOOT_COMPLETED)Exact alarms set via AlarmManager are cleared by the Android OS kernel whenever the phone shuts down or reboots. System 04 maintains an active index of pending triggers in its Room database. Upon receiving the android.intent.action.BOOT_COMPLETED broadcast, System 04 iterates over all active, un-triggered reminders and re-registers their exact hardware alarms with AlarmManager.IV. Production Class Architecture (Kotlin)1. Room Database Entities & DAOsKotlinpackage com.eunice.organization.data

import androidx.room.*

// --- REMINDER ENTITY ---
@Entity(tableName = "reminders")
data class ReminderEntity(
    @PrimaryKey val id: String,
    val title: String,
    val description: String?,
    val triggerTimeEpochMs: Long,
    val isRecurring: Boolean = false,
    val rrule: String? = null, // RFC-5545 Recurrence Rule string
    val isCompleted: Boolean = false,
    val isTriggered: Boolean = false,
    val priority: Int = 1 // 0 = Low, 1 = Normal, 2 = Urgent
)

@Dao
interface ReminderDao {
    @Query("SELECT * FROM reminders WHERE isCompleted = 0 AND isTriggered = 0 ORDER BY triggerTimeEpochMs ASC")
    suspend fun getPendingReminders(): List<ReminderEntity>

    @Query("SELECT * FROM reminders WHERE id = :id")
    suspend fun getReminderById(id: String): ReminderEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertReminder(reminder: ReminderEntity)

    @Query("UPDATE reminders SET isTriggered = 1 WHERE id = :id")
    suspend fun markTriggered(id: String)

    @Query("UPDATE reminders SET isCompleted = 1 WHERE id = :id")
    suspend fun markCompleted(id: String)
}

// --- NOTE ENTITY WITH FULL-TEXT SEARCH ---
@Entity(tableName = "notes")
data class NoteEntity(
    @PrimaryKey val id: String,
    val title: String,
    val content: String,
    val createdTimestamp: Long = System.currentTimeMillis(),
    val updatedTimestamp: Long = System.currentTimeMillis(),
    val category: String = "General"
)

@Dao
interface NoteDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertNote(note: NoteEntity)

    @Query("SELECT * FROM notes WHERE title LIKE '%' || :query || '%' OR content LIKE '%' || :query || '%' ORDER BY updatedTimestamp DESC")
    suspend fun searchNotes(query: String): List<NoteEntity>
}
2. Exact Alarm Scheduler (EuniceAlarmScheduler.kt)Encapsulates interactions with the Android OS AlarmManager.Kotlinpackage com.eunice.organization.engine

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import com.eunice.organization.data.ReminderEntity
import com.eunice.organization.receivers.ReminderBroadcastReceiver

class EuniceAlarmScheduler(private val context: Context) {

    private val alarmManager = context.getSystemService(AlarmManager::class.java)

    fun scheduleExactReminder(reminder: ReminderEntity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (!alarmManager.canScheduleExactAlarms()) {
                Log.w("EUNICE_ORG", "Exact alarm permission missing. Prompting user or falling back.")
                return
            }
        }

        val intent = Intent(context, ReminderBroadcastReceiver::class.java).apply {
            action = ACTION_TRIGGER_REMINDER
            putExtra(EXTRA_REMINDER_ID, reminder.id)
            putExtra(EXTRA_REMINDER_TITLE, reminder.title)
        }

        val pendingIntent = PendingIntent.getBroadcast(
            context,
            reminder.id.hashCode(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        // Wake the CPU even if device is in deep Doze Mode
        alarmManager.setExactAndAllowWhileIdle(
            AlarmManager.RTC_WAKEUP,
            reminder.triggerTimeEpochMs,
            pendingIntent
        )

        Log.i("EUNICE_ORG", "Exact alarm scheduled for '${reminder.title}' at ${reminder.triggerTimeEpochMs}")
    }

    fun cancelReminder(reminderId: String) {
        val intent = Intent(context, ReminderBroadcastReceiver::class.java).apply {
            action = ACTION_TRIGGER_REMINDER
        }
        val pendingIntent = PendingIntent.getBroadcast(
            context,
            reminderId.hashCode(),
            intent,
            PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE
        )
        pendingIntent?.let {
            alarmManager.cancel(it)
            it.cancel()
        }
    }

    companion object {
        const val ACTION_TRIGGER_REMINDER = "com.eunice.organization.TRIGGER_REMINDER"
        const val EXTRA_REMINDER_ID = "extra_reminder_id"
        const val EXTRA_REMINDER_TITLE = "extra_reminder_title"
    }
}
3. Calendar Provider Interop (CalendarRepository.kt)Handles reading and writing to native Android calendar accounts.Kotlinpackage com.eunice.organization.repository

import android.content.ContentResolver
import android.content.ContentValues
import android.context.Context
import android.provider.CalendarContract
import android.util.Log
import java.util.TimeZone

data class CalendarEvent(
    val title: String,
    val description: String?,
    val startTimeMs: Long,
    val endTimeMs: Long,
    val location: String? = null
)

class CalendarRepository(private val context: Context) {

    private val contentResolver: ContentResolver = context.contentResolver

    // Fetch primary calendar ID
    private fun getPrimaryCalendarId(): Long {
        val projection = arrayOf(CalendarContract.Calendars._ID, CalendarContract.Calendars.IS_PRIMARY)
        val cursor = contentResolver.query(
            CalendarContract.Calendars.CONTENT_URI,
            projection,
            null,
            null,
            null
        )
        
        cursor?.use {
            while (it.moveToNext()) {
                val id = it.getLong(0)
                val isPrimary = it.getInt(1) == 1
                if (isPrimary) return id
            }
        }
        return 1L // Default to calendar ID 1 if primary flag not explicitly set
    }

    fun createCalendarEvent(event: CalendarEvent): Boolean {
        return try {
            val calendarId = getPrimaryCalendarId()
            val values = ContentValues().apply {
                put(CalendarContract.Events.DTSTART, event.startTimeMs)
                put(CalendarContract.Events.DTEND, event.endTimeMs)
                put(CalendarContract.Events.TITLE, event.title)
                put(CalendarContract.Events.DESCRIPTION, event.description)
                put(CalendarContract.Events.EVENT_LOCATION, event.location)
                put(CalendarContract.Events.CALENDAR_ID, calendarId)
                put(CalendarContract.Events.EVENT_TIMEZONE, TimeZone.getDefault().id)
            }

            val uri = contentResolver.insert(CalendarContract.Events.CONTENT_URI, values)
            Log.i("EUNICE_ORG", "Calendar event created successfully: ${uri?.toString()}")
            uri != null
        } catch (e: SecurityException) {
            Log.e("EUNICE_ORG", "Permission denied for Calendar access", e)
            false
        }
    }
}
4. Boot Recovery Receiver (BootCompletedReceiver.kt)  Re-registers pending exact hardware alarms on phone restart.  Kotlinpackage com.eunice.organization.receivers

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.eunice.organization.data.EuniceDatabase
import com.eunice.organization.engine.EuniceAlarmScheduler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class BootCompletedReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            val pendingResult = goAsync()
            CoroutineScope(Dispatchers.IO).launch {
                try {
                    val db = EuniceDatabase.getInstance(context)
                    val scheduler = EuniceAlarmScheduler(context)
                    val pendingReminders = db.reminderDao().getPendingReminders()

                    for (reminder in pendingReminders) {
                        if (reminder.triggerTimeEpochMs > System.currentTimeMillis()) {
                            scheduler.scheduleExactReminder(reminder)
                        }
                    }
                } finally {
                    pendingResult.finish()
                }
            }
        }
    }
}
V. Step-by-Step Implementation Roadmap┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: DATABASE & ROOM PERSISTENCE (Week 1)                                                  │
│ - Set up Room Database with SQLCipher encryption support.                                      │
│ - Create `ReminderEntity`, `NoteEntity`, and `TaskEntity` schemas and DAOs.                     │
│ - Build unit tests validating thread-safe CRUD operations.                                     │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: ALARM SCHEDULER & BOOT RECOVERY (Week 2)                                              │
│ - Implement `EuniceAlarmScheduler` wrapping Android `AlarmManager`.                            │
│ - Create `ReminderBroadcastReceiver` and handle exact alarm triggers.                          │
│ - Register `BootCompletedReceiver` and verify rescheduling after device power cycles.          │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: CALENDAR CONTRACT INTEGRATION (Week 3)                                               │
│ - Build `CalendarRepository` to interface with native Android `CalendarContract`.              │
│ - Handle calendar permission requests (`READ_CALENDAR`, `WRITE_CALENDAR`).                     │
│ - Implement date range queries to retrieve upcoming user events.                              │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: DISPATCH BRIDGE TO SYSTEM 10 (Week 4)                                                 │
│ - Route all triggered alarms and reminders directly to System 10 (Attention System).           │
│ - Implement task completion feedback loops from voice commands in System 01.                   │
│ - Finalize FTS4 full-text search indexing on notes.                                           │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
VI. Failure Recovery, Edge Cases & Constraints1. Android Exact Alarm Restrictions (Android 12+ / 14+)Problem: Starting in Android 12 (API 31) and strictly enforced in Android 14 (API 34), the OS can revoke exact alarm scheduling (SCHEDULE_EXACT_ALARM) to save battery.Solution: Before scheduling, check alarmManager.canScheduleExactAlarms(). If false, fall back to setWindow() or dispatch a user system prompt directing them to grant the permission in Android Settings under Alarms & Reminders.2. Time Zone Changes & Daylight Saving TransitionsProblem: If the user travels across time zones, hardcoded epoch timestamps might trigger reminders at incorrect local times.Solution: Store both the UTC Epoch timestamp (triggerTimeEpochMs) and the original timezone string ID (timeZoneId). Register a BroadcastReceiver for Intent.ACTION_TIMEZONE_CHANGED to recalculate pending alarm trigger times dynamically when time zones shift.