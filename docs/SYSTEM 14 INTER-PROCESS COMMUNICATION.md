SYSTEM 14: INTER-PROCESS COMMUNICATION (IPC) & SERVICE BOUNDARY LAYER (Architecture & Implementation Blueprint)
I. Complete Architectural System Diagram

The Inter-Process Communication (IPC) & Service Boundary Layer acts as the high-speed nervous system connecting Process A (`:ui`)—which hosts the Flutter frontend and UI bindings—and Process B (`:core`)—which hosts System 01 through System 12 (Core Orchestrator, Llama/Whisper runtimes, Memory, and Hardware Sensors).

By separating the UI from the heavy AI processing across distinct OS process boundaries, the application guarantees that heavy LLM inference, vector matrix operations, or background audio synthesis will never trigger Out-Of-Memory (OOM) crashes in the UI, nor cause micro-stutters in the Flutter engine. System 14 manages the thread transitions and Binder IPC transactions.

Plaintext
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PROCESS A: FLUTTER UI SHELL (`com.orailnoor.privateagent`)                                                             │
│                                                                                                                        │
│   ┌───────────────────────────────────────────────┐        ┌───────────────────────────────────────────────────────┐   │
│   │ MINIMALIST FLUTTER UI                         │        │ IPC CLIENT MANAGER (`MainActivity.kt`)                │   │
│   │ - Renders Debug Console Logs                  │ ◄────► │ - Maintains `ServiceConnection` via `bindService()`.  │   │
│   │ - Invokes Dart `MethodChannel` triggers       │        │ - Exposes Android `EventChannel` streams back to Dart.│   │
│   └───────────────────────────────────────────────┘        └──────────────────────────┬────────────────────────────┘   │
│                                                                                       │                                │
10: └───────────────────────────────────────────────────────────────────────────────────────┼────────────────────────────────┘
                                                                                        │
                                    ┌───────────────────────────────────────────────────┴───────────────────┐
                                    │ ANDROID BINDER IPC BUS (Hardware Abstraction Layer)                  │
                                    │ - Asynchronous Token Streaming via AIDL Callbacks                     │
                                    │ - Zero-Copy Memory Transfers (`SharedMemory` / `ParcelFileDescriptor`)│
                                    └───────────────────────────────────────────────────┬───────────────────┘
                                                                                        │
┌───────────────────────────────────────────────────────────────────────────────────────┼────────────────────────────────┐
│ PROCESS B: DAEMON CORE (`com.eunice.app:core`)                                        │                                │
│                                                                                       ▼                                │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ EUNICE DAEMON SERVICE (AIDL Stub Implementation)                                                               │   │
│   │ - Receives structured MethodChannel payloads routed through IPC from Process A.                                │   │
│   │ - Broadcasts FSM state changes to the UI process using `RemoteCallbackList`.                                   │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ ALL AI ENGINES & ORCHESTRATION (Systems 01 - 12)                                                               │   │
│   │ - System 01 Core FSM | System 02 LLM Runtime | System 03 Voice STT/TTS | System 08 Memory                      │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘

II. Android System Hooks & API Matrix

IPC Component	Android Primary API	Technical Operational Purpose
Process Separation	android:process=":core" (Manifest)	Spawns the background AI daemon in a dedicated OS process with its own memory space and heap limit.
Interface Definition	AIDL (Android Interface Definition Language)	Generates strongly typed Kotlin IPC interfaces for bidirectional communication between the UI Activity and Core Service.
Callback Management	RemoteCallbackList<IEuniceCallback>	Thread-safe collection used by the `:core` process to broadcast real-time background status to the Flutter UI listener.
Crash Recovery & Heartbeat	IBinder.DeathRecipient	Notifies the UI process instantly if the heavy AI engine process is killed by the OS Low Memory Killer (LMK).

III. Core Responsibilities & Mechanics

1. Process Separation (android:process=":core")
Android enforces a strict memory heap cap per process (typically 256MB to 512MB depending on device specs). By isolating the native C++ LLM execution engine into `:core`, System 14 ensures that even if the AI engine consumes peak RAM during execution, it will never trigger an Out-Of-Memory (OOM) crash in the UI. 

2. Binding the MethodChannels to the Core
The core architectural fix required in the codebase is that `MainActivity.kt` must not just call `startForegroundService()`. It must call `bindService()` and hold a valid `IBinder` reference (`IEuniceService`). When Flutter triggers a `MethodChannel`, `MainActivity` acts as a proxy, forwarding the command over the Binder bus to the `:core` daemon.

3. Reactive Status Streaming Bridge
As the `:core` Daemon changes FSM states or executes actions, it emits string fragments across the Binder boundary using `RemoteCallbackList`. The `MainActivity` in Process A receives these via `IEuniceCallback` and pipes them directly into a Flutter `EventChannel` so the Dart UI can render the logs.

IV. Production Class Architecture (AIDL & Kotlin)

1. The AIDL Protocol Definitions

IEuniceCallback.aidl
```java
package com.eunice.ipc;

interface IEuniceCallback {
    // Fired for every token generated by System 02 LLM (if applicable)
    oneway void onTokenGenerated(in String token);

    // Fired when System 01 execution state changes (e.g., "Scraping Web", "Writing Note")
    oneway void onStateChanged(in String newStateDescription);

    // Fired when task completes or encounters an error
    oneway void onTaskCompleted(in String finalResultJson);
    oneway void onError(in String errorMessage);
}
```

IEuniceService.aidl
```java
package com.eunice.ipc;

import com.eunice.ipc.IEuniceCallback;

interface IEuniceService {
    void registerCallback(in IEuniceCallback callback);
    void unregisterCallback(in IEuniceCallback callback);

    void submitPrompt(in String promptText, in String contextJson);
    void cancelCurrentTask();
    String getSystemStatusJson();
}
```

2. UI Process Service Connector (MainActivity.kt Update)
The missing implementation required to bridge Flutter to the Core Daemon.

```kotlin
class MainActivity : FlutterActivity() {
    private var euniceService: IEuniceService? = null
    private var statusEventSink: EventChannel.EventSink? = null

    private val euniceConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, service: IBinder?) {
            euniceService = IEuniceService.Stub.asInterface(service)
            euniceService?.registerCallback(euniceCallbackStub)
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            euniceService = null
        }
    }

    private val euniceCallbackStub = object : IEuniceCallback.Stub() {
        override fun onStateChanged(newStateDescription: String) {
            runOnUiThread { statusEventSink?.success(newStateDescription) }
        }
        // Implement other callbacks...
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        // Bind to the :core Daemon
        val intent = Intent(this, EuniceDaemonService::class.java)
        startForegroundService(intent) // Ensure it stays alive
        bindService(intent, euniceConnection, Context.BIND_AUTO_CREATE)

        // Setup EventChannel to push core updates to Flutter
        EventChannel(flutterEngine.dartExecutor.binaryMessenger, "com.eunice.app/core_events")
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    statusEventSink = events
                }
                override fun onCancel(arguments: Any?) {
                    statusEventSink = null
                }
            })

        // Setup MethodChannel to push commands to Core
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "com.eunice.app/core")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "submitPrompt" -> {
                        euniceService?.submitPrompt(call.argument("prompt"), "{}")
                        result.success(true)
                    }
                }
            }
    }
}
```

V. Failure Recovery, Edge Cases & Constraints

1. LMK Daemon Crash
Problem: Android's Low Memory Killer kills the `:core` process.
Solution: Because `MainActivity` uses `BIND_AUTO_CREATE`, Android will automatically attempt to revive the service. Furthermore, `EuniceDaemonService` uses `START_STICKY`, ensuring high resilience.

2. TransactionTooLargeException
Problem: Passing large contexts directly over AIDL crashes the IPC bus.
Solution: Because the UI relies mostly on text logs and commands, payload sizes remain small. Any massive file processing should occur locally within the `:core` daemon, completely avoiding the 1MB intent cap.