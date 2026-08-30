# ENGINE 57: AUTHENTICATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Protects EUNICE from unauthorized access. Since EUNICE has deep access to emails, messages, and files, he must ensure the person speaking to him or opening the app is the actual device owner.

**Working Model:**
- Secures the main UI using Android BiometricPrompt.
- Works in tandem with Engine 14 (Confirmation) for High-Risk actions.

## 2. System Design & Architecture
```mermaid
graph TD
    A[App Opened / High Risk Action] --> B[Authentication Engine]
    B --> C[BiometricPrompt UI]
    C -->|Success| D[Unlock Keystore]
    C -->|Fail| E[Lock App / Abort Action]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 13 (UI):** On app launch.
- **Engine 14 (Confirmation):** Before executing dangerous tools.

**Outputs Sent To:**
- **Android OS:** Cryptographic keystore unlock.

## 4. Implementation Logic & Code Structure
**Dependencies:** `androidx.biometric:biometric`.

**Core Interfaces (Kotlin):**
```kotlin
class AuthenticationEngine(private val activity: FragmentActivity) {
    
    fun requireAuth(onSuccess: () -> Unit, onFailure: () -> Unit) {
        val promptInfo = BiometricPrompt.PromptInfo.Builder()
            .setTitle("EUNICE Security")
            .setSubtitle("Verify identity to proceed")
            .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
            .build()
            
        val biometricPrompt = BiometricPrompt(activity, ContextCompat.getMainExecutor(activity),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    onSuccess()
                }
                override fun onAuthenticationFailed() {
                    onFailure()
                }
            })
            
        biometricPrompt.authenticate(promptInfo)
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Biometrics Hardware Broken**
  - *Trigger:* Fingerprint sensor is damaged.
  - *Fallback:* Android natively falls back to the Device PIN/Pattern (`DEVICE_CREDENTIAL`). The engine relies on the OS to handle this.
