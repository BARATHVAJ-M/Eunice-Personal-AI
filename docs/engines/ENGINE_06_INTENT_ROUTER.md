# ENGINE 06: INTENT ROUTER (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Intent Router is the gatekeeper between the user's raw text and the execution layers. It sits in **Tier 1 (Zero-LLM APU)**. Its entire job is to intercept simple commands (like "turn on the flashlight") and execute them instantly via scripts, completely bypassing the heavy LLM to save battery and time.

**Working Model:**
- Operates using fast Regular Expressions (Regex), exact string matching, and lightweight TF-IDF keyword classification.
- Only if the router completely fails to map the intent to a hardcoded rule will it escalate the text to Engine 01 (Core AI).
- **CRITICAL OPTIMIZATION (RAG BYPASS):** If a command is recognized as Tier 1 (e.g., "turn on flashlight", "what time is it"), the router sends a strict `BYPASS_RAG` flag. Engine 22 (Vector DB) is explicitly blocked from spinning up to save RAM and CPU cycles.

## 2. System Design & Architecture

```mermaid
graph TD
    A[Text from Engine 03 / UI] --> B{Tier 1: Regex & Keyword Match}
    B -->|Matches 'Set alarm for *'| C[Map to ALARM_INTENT]
    B -->|Matches 'Call *'| D[Map to CALL_INTENT]
    B -->|No Match / Complex| E[Escalate to Tier 3: Engine 01]
    C --> F[Execute System 05 App Control]
    D --> F
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 03 (STT):** Spoken text strings.
- **System 13 (UI):** Typed text commands.

**Outputs Sent To:**
- **Tool Registry (Engine 07):** Direct triggers for simple tools.
- **Engine 01 (Core AI):** Escalates complex requests (e.g., "Summarize this email and draft a reply").

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class IntentRouter {
    private val regexRules = mapOf(
        Regex("(?i)^(set|create) an alarm for (.+)") to IntentType.ALARM,
        Regex("(?i)^(call|dial) (.+)") to IntentType.CALL,
        Regex("(?i)^(turn on|enable) (flashlight|torch)") to IntentType.FLASHLIGHT
    )

    fun route(input: String): ExecutionPayload {
        for ((regex, intent) in regexRules) {
            val match = regex.find(input)
            if (match != null) {
                // Instantly execute in Tier 1 (0 RAM footprint)
                return parseFastIntent(intent, match.groupValues).apply { bypassRag = true }
            }
        }
        
        // Escalate to heavy LLM (Allows RAG)
        return ExecutionPayload(type = IntentType.ESCALATE_TO_LLM, rawText = input, bypassRag = false)
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Ambiguous Command Mapping**
  - *Trigger:* User says "Call off the alarm". Regex mistakenly triggers `CALL_INTENT` instead of `ALARM_INTENT`.
  - *Fallback:* If a Tier 1 tool fails validation (e.g., trying to call a contact named "off the alarm"), the Tool Registry catches the failure and forcefully kicks the original text back up to Tier 3 (Engine 01) for proper LLM contextual processing.
