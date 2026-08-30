# ENGINE 55: INPUT METHOD ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
To be a true system-wide assistant, EUNICE needs an Input Method Editor (IME) - essentially a custom Android Keyboard. This allows the user to invoke EUNICE's LLM directly inside any app (WhatsApp, Twitter, Email) to draft messages without switching apps.

**Working Model:**
- Extends Android's `InputMethodService`.
- Replaces the default keyboard or acts as an accessibility overlay keyboard.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User taps text field in WhatsApp] --> B[EUNICE Keyboard appears]
    B --> C[User dictates: 'Tell him I'll be 5 mins late']
    C --> D[Engine 01 (LLM) Drafts Message]
    D --> E[Keyboard commits text to WhatsApp field]
    E --> F[User taps send in WhatsApp]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 03 (STT):** User dictates to the keyboard.

**Outputs Sent To:**
- **Android OS:** `InputConnection.commitText()`.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `InputMethodService`.

**Core Interfaces (Kotlin):**
```kotlin
class EuniceIME : InputMethodService() {
    
    fun onAiGeneratedText(text: String) {
        val inputConnection = currentInputConnection
        inputConnection?.commitText(text, 1)
    }
    
    // UI binding to trigger Voice Input or text expansion macros
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Password Fields**
  - *Trigger:* User taps a password field. AI generation should be disabled for security.
  - *Fallback:* The IME detects `InputType.TYPE_TEXT_VARIATION_PASSWORD`. It immediately disables STT and LLM injection, switching to a standard secure QWERTY layout to prevent accidentally logging passwords in EUNICE's memory.
