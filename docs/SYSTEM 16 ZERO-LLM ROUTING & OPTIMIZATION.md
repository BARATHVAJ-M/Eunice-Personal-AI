SYSTEM 16: ZERO-LLM ROUTING & EXTREME OPTIMIZATION (Architecture & Blueprint)

I. The Zero-LLM Philosophy
The greatest bottleneck in local Android AI is RAM constraint and thermal throttling caused by loading Large Language Models (LLMs). System 16 enforces a strict "Zero-LLM First" policy. The system is designed to treat the Heavy LLM (System 02) as a highly expensive, last-resort module. Over 80% of daily tasks (setting alarms, controlling apps, reading short messages) must be executed natively using almost 0MB of LLM RAM.

Plaintext
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ SYSTEM 16: THE THREE-TIER ESCALATION ARCHITECTURE                                                                      │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ TIER 1: ZERO-LLM APU (Android Processing Unit) | RAM FOOTPRINT: ~1MB                                           │   │
│   │ - Uses deterministic pure Java Regex parsing (`java.util.regex.Pattern`) and hardcoded logic.                  │   │
│   │ - Task: "Set alarm for 7 AM", "Turn on WiFi", "Call Mom"                                                       │   │
│   │ - ACTION: Executes instantly via Android APIs. LLM REMAINS ASLEEP.                                             │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │ Fallback (Command is slightly complex)                                         │
│                                   ▼                                                                                │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ TIER 2: SCRIPT / AGENT LAYER | RAM FOOTPRINT: ~10MB - 30MB                                                     │   │
│   │ - Uses lightweight Python-style scripts or deterministic APIs (OpenWeather, NewsAPI).                          │   │
│   │ - Task: "Is it going to rain today?", "Read the latest headline."                                              │   │
│   │ - ACTION: Fetches JSON data, uses pre-defined TTS strings ("It is currently 25 degrees"). LLM REMAINS ASLEEP.  │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │ Fallback (Command requires deep reasoning or open conversation)                │
│                                   ▼                                                                                │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ TIER 3: HEAVY LLM WAKE-UP | RAM FOOTPRINT: 1GB - 3GB+                                                          │   │
│   │ - Spools up Llama/Qwen into RAM.                                                                               │   │
│   │ - Task: "Write a polite email to John explaining why I am late based on my calendar."                          │   │
│   │ - ACTION: Generates text, orchestrates complex DAG plan.                                                       │   │
│   │ - POST-ACTION: Immediately unloads model from RAM (Cold-Storage Policy).                                       │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘

II. The Fast-Path Supported Task Matrix (Zero-LLM Guaranteed)
The following commands bypass the LLM completely, routing directly from System 03 (STT) to System 05 (Device Control) or System 04 (Organization):

1. Time & Alarms: "Wake me up at 6", "Set timer for 10 minutes", "What time is it in Tokyo?"
2. Device Toggles: "Flashlight on", "Turn off WiFi", "Bluetooth on", "Mute my phone"
3. Media Control: "Play Spotify", "Pause music", "Next track", "Volume up"
4. App Navigation: "Open WhatsApp", "Launch Camera", "Go to Home Screen"
5. Basic Communications: "Call John", "Read my last SMS"
6. Basic Math/Conversions: "What is 15 percent of 400?", "Convert 10 miles to kilometers"
7. Weather: "Weather today", "Will it rain?"

Implementation Strategy:
To maintain Ultra Low Memory, Tier 1 uses pure Java Regex (`java.util.regex.Pattern`) instead of heavy ML packages like Google ML Kit. This avoids importing heavy Play Services binaries.
Kotlin snippet (ZeroLlmRouter):
```kotlin
val alarmPattern = Pattern.compile("(?:set (?:an )?alarm for|wake me up at)\\s+(\\d{1,2}(?::\\d{2})?\\s*(?:am|pm)?)")
val alarmMatcher = alarmPattern.matcher(trimmedPrompt)
if (alarmMatcher.find()) {
    // Fire ActionCategory.ALARM_TIMER instantly
}
```

III. Emergency Override & Notification Triage (0MB RAM Filters)
When a device receives a notification or call, standard AI agents wake up the LLM to summarize it, draining battery. System 16 uses a deterministic, rule-based Triage Engine that tracks emergencies and bypasses silent modes without the LLM.

1. Emergency Call Tracker (Silent Mode Bypass)
- Logic: `ZeroLlmRouter.kt` maintains a lightweight `HashMap<String, Int>` of missed calls from the last 15 minutes.
- Trigger: If `recordMissedCall(callerId)` detects the same contact calls >= 4 times, the rule-engine assumes a critical emergency.
- Action: EUNICE overrides Android's `RINGER_MODE_SILENT` or Do Not Disturb, routing voice through the alarm stream: *"Sir, you have 4 missed calls from [Name]. Please check it, it may be an emergency."*

2. Notification Triage Flow
- App Blacklist Check: Is it from Instagram, Swiggy, or a game? -> DISCARD (Do not alert).
- Keyword Regex Scanner: Does the text contain `["emergency", "urgent", "important", "help"]`? -> PROCEED to Voice Alert.
- Action: EUNICE speaks (even in silent): *"Sir, important notification from [Sender], you may want to check it."*
- All other notifications are silently logged to the SQLite database for end-of-day summary. The LLM is never loaded.

3. Fast-Response Voice Hook
- If EUNICE triggers an emergency voice alert, the microphone opens for 5 seconds (Tier 1 mode).
- If you say: *"Reply to them, I'm busy"*, Tier 1 Regex captures the intent (`INTENT_QUICK_REPLY_BUSY`).
- Action: Uses Android SMSManager to instantly reply *"I'm busy right now, I will call you back."* without waking the LLM.

IV. The Cold-Storage LLM Policy (RAM & Thermal Management)
Even when the LLM (Tier 3) is forced to wake up, it must not stay alive indefinitely. `ModelInferenceManager.kt` enforces the cold-storage policy.

1. Eager Unloading: Once a complex response is generated and TTS begins speaking, System 16 triggers an aggressive memory unmap via JNI (calling `NativeLlamaBridge.freeModelNative()`). The RAM footprint instantly drops back to ~50MB.
2. Thermal Throttling Hook: `ModelInferenceManager` registers a `PowerManager.ThermalStatusListener`.
```kotlin
powerManager?.addThermalStatusListener { status ->
    if (status >= PowerManager.THERMAL_STATUS_SEVERE) {
        // OVERHEATING: Force kill Tier 3. 
        isThermalThrottled = true
        unloadModel()
    }
}
```
If the phone gets too hot, EUNICE refuses to process heavy AI tasks and only accepts Tier 1/Tier 2 deterministic Regex commands until the device cools down.

V. Summary of Optimizations
By structuring EUNICE as a traditional software application (Tier 1/2) that only occasionally consults an AI (Tier 3), you guarantee snappy, 0-latency responses for daily tasks, zero battery drain from idle listening, and robust performance on low-end hardware without requiring any massive ML frameworks.
