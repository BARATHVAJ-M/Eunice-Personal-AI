# ENGINE 68: COLD START VOICE PROTOCOL (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Cold Start Voice Protocol activates when EUNICE is woken up from an idle state via the Wake Word ("Hey EUNICE") or a hardware button. It orchestrates the immediate, friendly greeting and checks for any missed, important context before answering the user's query.

**Working Model:**
- Operates on Wake Word detection (Engine 05).
- Follows a strict protocol: Greet -> Triage Context -> Ask for Input -> Listen.
- Adheres strictly to the "Best Friend" persona, ensuring the greeting is warm, dynamic, and contextually aware (e.g., "Good morning!", "Welcome back, sir!").

## 2. System Design & Architecture
```mermaid
graph TD
    A[Wake Word Detected (Engine 05)] --> B[Initialize Engine 68 Protocol]
    B --> C{Context & Sensor Check (Engine 11)}
    C -->|Morning| D[Generate Morning Greeting]
    C -->|Night| E[Generate Evening Greeting]
    D --> F[Check Memory (System 08) for missed items]
    E --> F
    F -->|Missed Calls/Urgent Emails| G[Append Triage Summary]
    F -->|No Urgent Items| H[Standard Greeting]
    G --> I[TTS Engine 04 Speaks: 'Good morning sir, you have 2 missed calls...']
    H --> I[TTS Engine 04 Speaks: 'Hey there, how can I help?']
    I --> J[Open STT Engine 03 listening window]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 05 (Wake Word):** The trigger event.
- **ENGINE_11_SITUATION_CONTEXT_ENGINE:** Time of day, battery, location.
- **Agent 17 (Notification Triage):** Quick summary of missed events.

**Outputs Sent To:**
- **Engine 04 (TTS):** To speak the greeting.
- **Engine 03 (STT):** To immediately start listening after speaking.

## 4. Implementation Logic & Code Structure
**Dependencies:** None (Orchestrator script).

**Core Interfaces (Kotlin):**
```kotlin
class ColdStartVoiceProtocol(
    private val tts: TextToSpeechEngine,
    private val stt: SpeechToTextEngine,
    private val contextEngine: SituationEngine,
    private val triageAgent: NotificationTriageAgent
) {
    suspend fun executeProtocol() {
        val context = contextEngine.getCurrentContext()
        val greeting = generateGreeting(context)
        
        val missedItems = triageAgent.getUrgentSummaryStr()
        val finalSpeech = if (missedItems.isNotEmpty()) {
            "$greeting $missedItems. What would you like to do?"
        } else {
            "$greeting What's up?"
        }
        
        tts.speakBlocking(finalSpeech)
        
        // Immediately start listening for user command
        stt.listenShortCommand { command ->
            IntentRouter.route(command)
        }
    }

    private fun generateGreeting(context: ContextFrame): String {
        // Simple contextual greeting logic based on time
        val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        return when {
            hour in 5..11 -> "Good morning, my friend!"
            hour in 12..17 -> "Good afternoon!"
            else -> "Good evening!"
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: TTS Engine Unavailable**
  - *Trigger:* Audio stream is blocked or TTS failed to load.
  - *Fallback:* Immediately haptic vibrate and pop up a UI visual indicator so the user knows EUNICE is listening, skipping the spoken greeting.
- **CRITICAL FAILURE: Microphone Blocked after Greeting**
  - *Trigger:* Greeting plays, but OS denies STT mic access.
  - *Fallback:* TTS gracefully announces: "Sorry, I can't access the microphone right now."
