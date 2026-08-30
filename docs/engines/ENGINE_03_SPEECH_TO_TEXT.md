# ENGINE 03: SPEECH-TO-TEXT (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Speech-To-Text (STT) Engine is responsible for transcribing the user's spoken audio into raw text strings that EUNICE can process. It bridges the gap between the physical microphone and the digital Intent Router (Engine 06).

**Working Model:**
- **CRITICAL OPTIMIZATION (HYBRID STT):** Uses Android's native `SpeechRecognizer` (0MB RAM overhead) for all short, quick commands (Tier 1).
- Whisper.cpp (150MB+ RAM overhead) is ONLY loaded into memory if the user explicitly triggers a "Long Dictation" mode (e.g., dictating an email). Whisper is immediately unloaded after dictation completes.
- Handles continuous listening (dictation) as well as command-based transcription.
- **MULTILINGUAL SUPPORT:** Actively configured to listen and accurately transcribe in both **Tamil** and **English** seamlessly, recognizing the language dynamically.

## 2. System Design & Architecture
The STT engine processes audio buffers in real-time.

```mermaid
graph LR
    A[Microphone Stream] --> B(VAD - Voice Activity Detection)
    B -->|Voice Detected| C{Check Dictation Mode}
    C -->|Short Command| D[Native Android SpeechRecognizer]
    C -->|Long Dictation| E[Whisper.cpp Inference]
    D --> F[Raw Text String]
    E --> F
    F --> G[System 01 Intent Router]
    B -->|Silence Detected| H[Pause / Submit Buffer]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 07 (Sensory):** Microphone audio bytes (16kHz PCM data).
- **Engine 05 (Wake Word):** Receives the trigger to start full transcription.

**Outputs Sent To:**
- **Engine 06 (Intent Router):** Sends the final transcribed string for routing.

## 4. Implementation Logic & Code Structure
**Dependencies:** `whisper.cpp` JNI bindings OR Android `SpeechRecognizer`.

**Core Interfaces (Kotlin):**
```kotlin
class SpeechToTextEngine(private val context: Context) {
    private val nativeRecognizer = SpeechRecognizer.createSpeechRecognizer(context)
    
    fun listenShortCommand(onResult: (String) -> Unit) {
        // Fast, 0-RAM overhead execution using Android Native
        // Check for Tamil offline support before using native
        if (isTamilOfflineSupported(context)) {
            nativeRecognizer.startListening(intent)
        } else {
            listenLongDictation(onResult) // Fallback to Whisper.cpp
        }
    }

    private fun isTamilOfflineSupported(context: Context): Boolean {
        // Implementation to check if Tamil language pack is available offline
        return false // Placeholder
    }

    fun listenLongDictation(onResult: (String) -> Unit) {
        // Heavy, loads Whisper.cpp JNI into RAM
        val whisper = WhisperEngine()
        whisper.start()
        // Unload immediately when done to save RAM
        whisper.release()
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Microphone Blocked**
  - *Trigger:* Another app (e.g., Phone Dialer) holds the microphone lock.
  - *Fallback:* Abort listening, throw a silent error to System 12. Display a UI toast indicating mic is in use.
- **NON-CRITICAL: Heavy Background Noise**
  - *Trigger:* Whisper model hallucinates or outputs gibberish due to wind/traffic.
  - *Fallback:* Engine 06 Intent Router will fail to parse a command and will ask the user via TTS: "I couldn't hear that clearly, please repeat."
