# ENGINE 42: PREFERENCE ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Preference Engine manages the user's hardcoded operational preferences. This dictates *how* EUNICE behaves, not just what he knows. (e.g., "Always speak in a quiet voice after 10 PM", "Never read my emails aloud").

**Working Model:**
- Sits in Tier 1.
- Operates as a fast, cached Key-Value store (Android `SharedPreferences` or `DataStore`).
- Polled by other engines before they execute actions.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 04 TTS] --> B{Preference Engine}
    B -->|Check 'Speak_After_10PM'| C[(DataStore)]
    C -->|Value: False| D[Mute TTS, Fallback to UI Notification]
    C -->|Value: True| E[Execute TTS]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 13 (UI):** When the user manually toggles settings.
- **Engine 01 (LLM):** If the user says "Stop talking so loud at night", the LLM triggers a tool to update this preference.

**Outputs Sent To:**
- **All Engines:** Acts as a global configuration object.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `Preferences DataStore`.

**Core Interfaces (Kotlin):**
```kotlin
class PreferenceEngine(private val context: Context) {
    
    // Cached in memory for 0ms lookup times
    private val cache = mutableMapOf<String, Any>()

    fun getBoolean(key: String, default: Boolean): Boolean {
        return cache[key] as? Boolean ?: default
    }

    suspend fun updatePreference(key: String, value: Any) {
        cache[key] = value
        // Persist to DataStore asynchronously
        dataStore.edit { prefs -> prefs[stringPreferencesKey(key)] = value.toString() }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Conflicting Preferences**
  - *Trigger:* User sets "Never read emails aloud" but then specifically asks "Read my latest email."
  - *Fallback:* Explicit user commands in the current session always override persistent negative preferences. Engine 06 (Intent Router) passes an `override_flags=true` parameter to bypass the Preference Engine constraint.
