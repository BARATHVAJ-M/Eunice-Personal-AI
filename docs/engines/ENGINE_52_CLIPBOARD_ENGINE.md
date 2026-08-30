# ENGINE 52: CLIPBOARD ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Clipboard Engine allows EUNICE to read what the user recently copied, or write text to the clipboard for the user to paste elsewhere.

**Working Model:**
- Wraps Android's `ClipboardManager`.
- Subject to strict Android 12+ privacy limitations (apps can only read the clipboard if they are in the foreground or if the user explicitly pastes).

## 2. System Design & Architecture
```mermaid
graph TD
    A[User: 'Summarize what I just copied'] --> B[Engine 06 Intent Router]
    B --> C{Clipboard Engine}
    C -->|Check Foreground State| D[ClipboardManager.primaryClip]
    D --> E[Extract Text]
    E --> F[Pass to Engine 01 for Summarization]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** Requests to write to clipboard.
- **Engine 06 (Intent Router):** Requests to read clipboard for immediate action.

**Outputs Sent To:**
- **Android OS:** Modifies the clipboard.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `ClipboardManager`.

**Core Interfaces (Kotlin):**
```kotlin
class ClipboardEngine(private val context: Context) {
    private val clipboard = context.getSystemService(ClipboardManager::class.java)

    fun readText(): String {
        if (clipboard.hasPrimaryClip()) {
            val item = clipboard.primaryClip?.getItemAt(0)
            return item?.text?.toString() ?: ""
        }
        return ""
    }

    fun writeText(text: String) {
        val clip = ClipData.newPlainText("EUNICE", text)
        clipboard.setPrimaryClip(clip)
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Background Read Blocked**
  - *Trigger:* EUNICE tries to read the clipboard via a voice command while the screen is off (Android 12+ privacy block).
  - *Fallback:* The engine throws a `SecurityException`. EUNICE must use TTS to say: "Sir, Android privacy policies require you to open my app on the screen before I can read your clipboard."
