# AGENT 17: NOTIFICATION TRIAGE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Notification Triage agent acts as EUNICE's secretary. It reviews the backlog of `NORMAL` priority notifications collected by Engine 09 over a period of time, intelligently groups them by context (e.g., separating "work emails" from "family texts"), and provides a concise verbal or UI-based summary.

**Working Model:**
- Triggered on-demand (e.g., when the user asks "What did I miss?").
- Can also be triggered automatically as part of the Cold Start Voice Protocol (Engine 68) when EUNICE wakes up.
- Groups identical apps, merges conversational threads, and extracts actionable items.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Query: What did I miss?] --> B[Fetch last 50 notifications from System 08 SQLite]
    B --> C[Group by App & Sender]
    C --> D[LLM Prompt: Summarize context and extract actions]
    D --> E[Synthesize Summary String]
    E --> F[Route to Engine 04 TTS]
    E --> G[Route to System 13 UI]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 08 (Memory SQLite):** The raw notification database.
- **Engine 01 (LLM):** Or Engine 68 triggers the agent execution.

**Outputs Sent To:**
- **Engine 04 (TTS):** Streams the natural language summary (e.g., "You have 3 emails from work and a text from Mom asking to call her back.")
- **System 13 (UI):** Pushes a card/list summary to the visual display for quick scanning.

## 4. Implementation Logic & Code Structure
**Dependencies:** Local LLM Runtime (Engine 02) or System 01 Reasoning.

**Core Interfaces (Kotlin):**
```kotlin
class NotificationTriageAgent(
    private val memoryDb: MemoryDatabaseEngine,
    private val tts: TextToSpeechEngine,
    private val ui: UiRenderEngine,
    private val llm: LlmEngine
) {
    suspend fun getUrgentSummaryStr(): String {
        val notifications = memoryDb.getNotificationsSince(System.currentTimeMillis() - 86400000L)
        if (notifications.isEmpty()) return ""
        val groupedByApp = notifications.groupBy { it.appName }
        return llm.generateSync("Extract a 1-sentence urgent summary from: $groupedByApp")
    }

    suspend fun summarizeMissedNotifications(sinceTimeMs: Long) {
        val notifications = memoryDb.getNotificationsSince(sinceTimeMs)
        if (notifications.isEmpty()) {
            tts.speak("You have no new notifications, sir.")
            return
        }

        // Grouping algorithm
        val groupedByApp = notifications.groupBy { it.appName }
        
        // Pass grouped string to LLM for conversational synthesis
        val prompt = buildTriagePrompt(groupedByApp)
        val summary = llm.generateSync(prompt)
        
        // Output exactly to TTS and UI (Do not route back to Engine 01)
        ui.displayNotificationSummaryCard(summary)
        tts.speak(summary)
    }

    private fun buildTriagePrompt(groups: Map<String, List<NotificationItem>>): String {
        return "Summarize these missed notifications concisely for the user. Do not read them literally. Group them logically:\n$groups"
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Too Many Notifications**
  - *Trigger:* User hasn't checked phone in 3 days, there are 500+ notifications. Passing all to LLM exceeds context window.
  - *Fallback:* Triage agent truncates the list, only keeping the 50 most recent, and adds an addendum: "You also have many older notifications that I have skipped."
- **CRITICAL FAILURE: LLM Runtime Unavailable**
  - *Trigger:* Battery is low, LLM cannot load to summarize.
  - *Fallback:* Agent falls back to a deterministic String builder: "You have ${groups.size} apps with notifications, including ${notifications.size} total messages."

## 6. Handoff Contract
- **Input Data Type:** SQL query bounds (timestamp) passed by Orchestrator or Engine 68.
- **Output Data Type:** Synthesized `String` summary.
- **Calling Sequence:**
  1. Instantiated lazily by Engine 68 during cold start or by Engine 01 when user asks "What did I miss?".
  2. Reads directly from System 08 SQLite (populated by Engine 09).
  3. Sends final summary directly to Engine 04 (TTS) and System 13 (UI).
