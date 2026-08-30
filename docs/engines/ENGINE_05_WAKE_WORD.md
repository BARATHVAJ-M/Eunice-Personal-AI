# ENGINE 05: WAKE WORD / ACTIVATION (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Wake Word Engine is a microscopic, always-on neural network. It listens 24/7 for a specific trigger phrase (e.g., "Hey EUNICE") without draining the battery. 

**Working Model:**
- Runs continuously in a lightweight Foreground Service.
- NEVER sends audio to the cloud. NEVER wakes up the main LLM.
- Only upon detecting the exact phonetic sequence does it trigger Engine 03 (STT) to start transcribing a command.

## 2. System Design & Architecture

```mermaid
graph TD
    A[Mic Always On 16kHz] --> B[Ring Buffer 2s]
    B --> C[Porcupine / openWakeWord C++ Model]
    C -->|Probability < 0.8| D[Discard Audio]
    C -->|Probability >= 0.8| E[Wake Word Detected]
    E --> F[Trigger Haptic Feedback]
    E --> G[Wake Engine 03 STT]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 07 (Sensory):** Raw microphone bytes.

**Outputs Sent To:**
- **Engine 68 (Cold Start):** Triggers the Cold Start Voice Protocol greeting.
- **Engine 03 (STT):** Opens the command listening window.

## 4. Implementation Logic & Code Structure
**Dependencies:** `Porcupine` Android SDK or `openWakeWord` TFLite models.

**Core Interfaces (Kotlin):**
```kotlin
class WakeWordEngine(private val context: Context) {
    
    // Process tiny chunks of audio (e.g., 512 frames)
    fun processAudioChunk(pcmBuffer: ShortArray) {
        val keywordIndex = porcupineManager.process(pcmBuffer)
        if (keywordIndex == 0) {
            onWakeWordDetected()
        }
    }

    private fun onWakeWordDetected() {
        // Trigger haptics
        val vibrator = context.getSystemService(Vibrator::class.java)
        vibrator?.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_CLICK))
        
        // Notify System 10
        EventBus.publish(WakeEvent())
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Microphone Blocked by OS**
  - *Trigger:* Android 11+ aggressively kills background microphone access if the app isn't active.
  - *Fallback:* Must utilize a strict `Foreground Service` with `FOREGROUND_SERVICE_MICROPHONE` type declared in the manifest, alongside a persistent notification to prevent OS execution limits.
- **NON-CRITICAL: False Positives**
  - *Trigger:* The TV says something that sounds like "EUNICE".
  - *Fallback:* If Engine 03 (STT) registers silence for 3 seconds after the wake word, it silently aborts the session without speaking.
