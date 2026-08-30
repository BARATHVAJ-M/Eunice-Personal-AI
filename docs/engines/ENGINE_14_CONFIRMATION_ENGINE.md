# ENGINE 14: CONFIRMATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
When the Risk Engine (13) flags an action as Medium or High risk, the Confirmation Engine handles the Human-In-The-Loop (HITL) pause. It halts execution, asks the user for explicit permission, and waits for a "Yes" or "No" before releasing the payload to the Tool Registry.

**Working Model:**
- Holds the execution payload in a temporary `PendingAction` memory block.
- Can request confirmation via TTS ("Shall I send this?") or a UI dialog.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Risk Engine triggers HITL] --> B[Generate Confirmation Prompt]
    B --> C[Speak: 'I am about to send X to Y. Confirm?']
    C --> D{Wait for User Response}
    D -->|User says 'Yes'| E[Release Payload to Tool Registry]
    D -->|User says 'No'| F[Abort & Clear PendingAction]
    D -->|Timeout (15s)| F
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 13 (Risk Engine):** The payload that was halted.
- **Engine 03 (STT):** Listens for the user's "Yes", "No", or "Cancel".

**Outputs Sent To:**
- **Engine 04 (TTS):** Generates the voice prompt.
- **Engine 07 (Tool Registry):** Releases the action upon approval.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class ConfirmationEngine(private val tts: EuniceTTS, private val stt: SpeechToTextEngine) {
    
    suspend fun requestConfirmation(actionDesc: String, risk: RiskLevel): Boolean = suspendCoroutine { cont ->
        if (risk == RiskLevel.HIGH) {
            // Trigger BiometricPrompt (Fingerprint/Face)
            triggerBiometricAuth { success -> cont.resume(success) }
        } else {
            // Trigger Voice Confirmation
            tts.speak("I am about to $actionDesc. Shall I proceed?")
            stt.startListening { response ->
                val approved = response.lowercase().contains("yes") || response.lowercase().contains("do it")
                cont.resume(approved)
            }
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Biometric Failure**
  - *Trigger:* User's fingerprint is wet and fails the High-Risk auth 3 times.
  - *Fallback:* Aborts the action entirely. Speaks: "Authentication failed. Action aborted." Does not fallback to voice, as High-Risk requires cryptographic proof of user presence.
