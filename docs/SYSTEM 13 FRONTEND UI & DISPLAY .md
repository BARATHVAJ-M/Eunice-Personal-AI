SYSTEM 13: FRONTEND UI & DISPLAY SHELL (Architecture & Design Blueprint)
I. Complete UI System Architecture Diagram

The Frontend Shell is entirely decoupled from the AI engines. In alignment with the **Ultra Low Memory** philosophy and the **OpenCode USB Console** architecture, the UI completely eschews heavy 3D graphics, holographic shaders, and native Jetpack Compose layouts. Instead, it utilizes a highly optimized, minimalist Flutter interface.

Because the EUNICE Android device primarily acts as a background execution node tethered to a Lubuntu laptop via USB, the phone's screen serves strictly as a Debug Console and Context Monitor. Its primary function is to render real-time state changes from System 01 without consuming RAM or GPU cycles that are required by the LLM.

Plaintext
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 13. FRONTEND UI & DISPLAY SHELL (Flutter / Dart)                                                                       │
│                                                                                                                        │
│   ┌───────────────────────────────────────────────┐        ┌───────────────────────────────────────────────────────┐   │
│   │ 1. NATIVE METHOD CHANNELS (Kotlin)            │        │ 2. MINIMALIST FLUTTER CANVAS (Dart)                   │   │
│   │ - Bridges System 01 to the Flutter Engine.    │ ◄────► │ - State A: Simple Chat UI (Like ChatGPT)              │   │
│   │ - Streams Accessibility Node events.          │        │ - State B: Minimal Text/Voice Input                   │   │
│   │ - Broadcasts FSM State Changes (e.g., IDLE)   │        │ - State C: Background Operation (No Overlay)          │   │
│   └───────────────────────────────────────────────┘        └──────────────────────────┬────────────────────────────┘   │
│                                                                                       │                                │
│   ┌───────────────────────────────────────────────────────────────────────────────────┴────────────────────────────┐   │
│   │ 3. GLOBAL SYSTEM OVERLAY (Fallback Native Toast / Status Bar)                                                  │   │
│   │ - Rather than a heavy floating WindowManager 3D orb, background execution state is communicated purely         │   │
│   │   via standard lightweight Android Notifications or Toasts, preserving maximum memory.                         │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘

II. The Core UI States & Transitions (The "Console Flow")

The Main Canvas operates on a strict, text-forward state machine optimized for zero GPU overhead.

State 1: The Simple Chat Interface (Main View)
Visuals: Operates exactly like the standard ChatGPT or Gemini mobile apps. A clean, minimalist conversational layout (built on your existing Private Agent codebase) with no complex graphics.
UI Elements: 
- A simple scrollable list of user prompts and EUNICE's text responses.
- Standard typing indicators.

State 2: Direct Execution Mode (Chat)
Visuals: A traditional chat layout overlay. A scrollable list of minimalist text bubbles.
Input Bar: A basic bottom text field. Used only when disconnected from the Lubuntu laptop or when manual override is required.

State 3: Background Overlay (Ultra-Low Memory)
Visuals: When EUNICE switches to another app (System 05 Action), the Flutter UI goes to the background.
Function: No floating orbs or overlays are drawn. EUNICE relies solely on system-level Notification updates or short Toast messages to indicate progress, ensuring 0MB of UI RAM is consumed while the LLM and Accessibility services operate on the foreground app.

III. Native Framework Matrix

UI Component	Framework / Architecture	Purpose
Core UI Canvas	Flutter / Dart	Provides a fast, cross-platform declarative UI. Compiles to native code but operates entirely independently of Android UI toolkits.
Native Bridge	MethodChannel / EventChannel	The critical IPC layer. `AgentAccessibilityService` streams screen dump JSONs via `EventChannel`, while `EuniceDaemonService` responds to `MethodChannel` triggers.
Background Progress	Android NotificationManager	Replaces heavy floating views. Background progress is shown as a persistent, silently updating notification.

IV. Detailed Screen & Component Blueprints

1. The Telemetry Dashboard
A dedicated view (or top bar) that queries the `MethodChannel` (`getSystemStatus`) every few seconds.
Displays:
- FSM State (e.g., `THINKING`, `EXECUTING_ACTION`)
- `AgentAccessibilityService` status (Running / Stopped)
- Current Model RAM Usage (if available).

2. The Command Stream (EventChannel Listener)
The core visual element. It subscribes to `com.privateagent/accessibility_events`. When the Native Android Accessibility Service captures screen nodes, the Flutter UI logs a summarized output: `[ACTION] Scrolling down on com.whatsapp`.

V. Implementation Roadmap

┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: FLUTTER-NATIVE BRIDGING (Completed/Active)                                            │
│ - Set up `FlutterActivity` inside `MainActivity.kt`.                                           │
│ - Implement `MethodChannel` for command execution (`startDaemon`, `getSystemStatus`).          │
│ - Implement `EventChannel` to stream Accessibility node streams.                               │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: FLUTTER CONSOLE UI (Week 1)                                                           │
│ - Build a simple, dark-mode Flutter layout using standard `ListView.builder` for logs.         │
│ - Implement a `TextField` to manually trigger Core System FSM prompts via MethodChannel.       │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: METRICS & NOTIFICATION FALLBACK (Week 2)                                              │
│ - Implement polling loop in Dart to fetch `getSystemStatus` JSON.                              │
│ - Strip out any remaining OpenGL/Native Views in Kotlin to free memory.                        │
│ - Build dynamic Notification updater in `EuniceDaemonService` to replace floating overlays.    │
└───────────────────────────────┴────────────────────────────────────────────────────────────────┘

VI. Hardware Constraints & UI Edge Cases

1. Flutter Engine Memory Overhead
The Problem: While Flutter is highly optimized, the Dart VM and Flutter Engine itself consume a baseline of 50-100MB of RAM. If the system is under extreme memory pressure while running the 3B parameter LLM, Android might kill the UI.
The Solution: The UI (`MainActivity`) is deliberately treated as disposable. The actual intelligence lives in `EuniceDaemonService.kt`. If Android kills the Flutter UI to free memory for the LLM, the Daemon service will continue executing the task in the background without failure.

2. Overlay Permission Fallback
The Problem: Android heavily restricts `SYSTEM_ALERT_WINDOW`.
The Solution: Because the UI relies on Notifications instead of WindowManager overlays, EUNICE completely circumvents this permission requirement, reducing user setup friction and increasing background stability.