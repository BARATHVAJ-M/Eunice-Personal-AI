SYSTEM 12: EVENT & BACKGROUND SYSTEM (Architecture & Implementation Blueprint)
I. Complete Architectural System Diagram

The Event & Background System is the foundational heartbeat of EUNICE. Its sole responsibility is to keep the AI responsive and alive within Android’s highly restrictive, battery-optimized ecosystem.

Android is explicitly designed to kill background processes. System 12 prevents this by managing the application lifecycle and routing OS-level broadcasts. In alignment with the **Ultra Low Memory** and **USB-Tethered Console** philosophies, heavy deferred background queues (WorkManager) have been completely stripped out. Because EUNICE runs on a phone connected to a laptop via USB for coding tasks, it relies on the physical continuous power supply to bypass aggressive battery optimizations naturally.

Plaintext
                               ┌──────────────────────────────────────────────────────────┐
                               │                 ANDROID OS KERNEL                        │
                               │  [System Boot] [Low Memory Killer (LMK)]                 │
                               └────────────┬─────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 12. EVENT & BACKGROUND SYSTEM                                                                                          │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. SYSTEM EVENT RECEIVER (Broadcast Layer)                                                                     │   │
│   │    - Intercepts `ACTION_BOOT_COMPLETED`.                                                                       │   │
│   │    - Instantly restarts the service if the phone reboots.                                                      │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. LIFECYCLE & PROCESS ORCHESTRATOR                                                                            │   │
│   │                                                                                                                │   │
│   │ ┌─────────────────────────────────────────┐                                                                    │   │
│   │ │ FOREGROUND DAEMON SERVICE               │                                                                    │   │
│   │ │ - Hosts System 01 (Core Orchestrator).  │                                                                    │   │
│   │ │ - Binds a persistent Notification UI    │                                                                    │   │
│   │ │   to elevate process priority above LMK.│                                                                    │   │
│   │ │ - Sets `START_STICKY` for OS recovery.  │                                                                    │   │
│   │ └──────────────────────┬──────────────────┘                                                                    │   │
│   └────────────────────────┼───────────────────────────────────────────────────────────────────────────────────────┘   │
│                            │                                                                                           │
│                            ▼                                                                                           │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. RESOURCE & WAKE-LOCK CONTROLLER                                                                             │   │
│   │    - Acquires temporary `PartialWakeLock` (8000ms) during critical LLM execution or TTS                        │   │
│   │      generation to prevent CPU sleep when the screen is off.                                                   │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Guarantees Execution Context
                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │                    ALL EUNICE SUBSYSTEMS                 │
                               │  Ensures models, sensors, and execution pipelines have   │
                               │  the CPU cycles required to complete their tasks safely. │
                               └──────────────────────────────────────────────────────────┘

II. Android System Hooks & API Matrix
Component	Android Primary API	Required Permissions	Lifecycle Strategy
Persistent Execution	ForegroundService	FOREGROUND_SERVICE	Binds the main Orchestrator to a persistent notification, elevating process priority.
CPU Protection	PowerManager.WakeLock	WAKE_LOCK	Acquires temporary locks when routing LLM requests, preventing CPU suspension.

III. Core Responsibilities & Mechanics

1. Evasion of the Low Memory Killer (LMK)
Android assigns an Out-Of-Memory (OOM) adjustment score (`oom_adj`) to every app. Background apps get a high score and are killed first when RAM runs out. By running System 01 inside a `ForegroundService` tied to an ongoing notification (e.g., a small EUNICE icon in the status bar), the OS lowers the `oom_adj` score, treating EUNICE with the same priority as an actively playing Spotify music track.

2. USB-Tethered Bypass
Instead of using heavy WorkManager instances to schedule memory cleanup when the device enters a charging state, EUNICE assumes a persistent power connection to the OpenCode Lubuntu console via USB. This completely nullifies the need for aggressive battery workarounds or App Standby Bucket management.

3. CPU Wake-Locks
When a request is submitted to the LLM router, the screen is often off, and the CPU is in deep sleep. System 12 briefly acquires a `PowerManager.WakeLock` to hold the CPU awake just long enough for the LLM to finish thinking and speaking, releasing it immediately afterward to prevent unnecessary heating.

IV. Production Class Architecture (Kotlin)

1. Persistent Lifecycle Service (EuniceDaemonService.kt)
This is the ultimate host for System 01 (Orchestrator). It acts as the anchor keeping the application alive and routing cross-process communication via AIDL / Binder.

```kotlin
package com.eunice.background

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.os.RemoteCallbackList
import android.util.Log
import com.eunice.core.EuniceCoreFsm
import com.eunice.inference.ModelInferenceManager
import com.eunice.ipc.IEuniceCallback
import com.eunice.ipc.IEuniceService
import com.eunice.router.ZeroLlmRouter
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import org.json.JSONObject

class EuniceDaemonService : Service() {

    companion object {
        private const val TAG = "EUNICE_DAEMON_SYS12"
        private const val CHANNEL_ID = "eunice_daemon_channel"
        private const val NOTIFICATION_ID = 9001
    }

    private lateinit var wakeLock: PowerManager.WakeLock
    private lateinit var zeroLlmRouter: ZeroLlmRouter
    private lateinit var modelManager: ModelInferenceManager
    private lateinit var coreFsm: EuniceCoreFsm

    private val serviceScope = CoroutineScope(Dispatchers.Default + SupervisorJob())
    private val callbacks = RemoteCallbackList<IEuniceCallback>()

    private val binder = object : IEuniceService.Stub() {
        override fun submitPrompt(prompt: String, contextJson: String) {
            // WakeLock prevents CPU sleep while the LLM generates a response
            acquireTemporaryWakeLock(8000L)
            serviceScope.launch {
                coreFsm.processUserRequest(prompt) { responseText ->
                    // ... Callback to UI
                }
            }
        }
        // ... Other Binder methods
    }

    override fun onCreate() {
        super.onCreate()
        val powerManager = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = powerManager.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Eunice::ExecutionWakeLock")

        createNotificationChannel()
        startForeground(NOTIFICATION_ID, buildOngoingNotification())

        // Initialize Core Engines
        zeroLlmRouter = ZeroLlmRouter(this)
        modelManager = ModelInferenceManager(this)
        // Initialize FSM ...
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // START_STICKY tells Android: Restart service automatically if killed under extreme memory pressure
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder {
        return binder
    }

    fun acquireTemporaryWakeLock(timeoutMs: Long = 10000L) {
        if (!wakeLock.isHeld) {
            wakeLock.acquire(timeoutMs)
            Log.i(TAG, "Temporary CPU WakeLock acquired for ${timeoutMs}ms")
        }
    }

    private fun buildOngoingNotification(): Notification {
        return Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("EUNICE Core")
            .setContentText("Awaiting input.")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .build()
    }

    private fun createNotificationChannel() {
        val channel = NotificationChannel(CHANNEL_ID, "EUNICE Core Service", NotificationManager.IMPORTANCE_MIN)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }
}
```