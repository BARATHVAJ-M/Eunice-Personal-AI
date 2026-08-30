# ENGINE 30: EMAIL ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Email Engine allows EUNICE to read, search, draft, and send emails on behalf of the user. Instead of relying purely on UI scraping (which is fragile), this engine integrates directly with standard email protocols or official APIs (e.g., Gmail API, IMAP/SMTP).

**Working Model:**
- Operates in the background.
- Syncs metadata of incoming emails to detect urgency.
- Drafts emails using the LLM (Engine 01), but only sends them after passing the Risk Engine (13) and Confirmation Engine (14).

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 / User Request] --> B{Email Engine}
    B --> C[OAuth 2.0 Token Manager]
    C --> D[Gmail REST API / IMAP]
    D -->|Fetch List| E[Parse Subjects & Senders]
    D -->|Send Mail| F[Trigger System 14 Confirmation]
    F -->|Approved| G[Execute HTTP POST to send]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 10 (Proactive):** Checks for unread high-priority emails to include in the Voice Greeting.

**Outputs Sent To:**
- **Engine 01 (LLM):** Formats raw email bodies into clean text for summarization.

## 4. Implementation Logic & Code Structure
**Dependencies:** Google Auth Library, Google API Client for Android.

**Core Interfaces (Kotlin):**
```kotlin
class EmailEngine(private val context: Context) {
    
    // Medium Risk Action
    suspend fun sendEmail(to: String, subject: String, body: String): Boolean {
        // Build MIME message
        // Authenticate via OAuth
        // Execute network request
        return true
    }

    suspend fun getUnreadEmails(maxResults: Int): List<EmailData> {
        // Query inbox for label:UNREAD
        return listOf()
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Token Expired**
  - *Trigger:* OAuth 2.0 refresh token expires or is revoked.
  - *Fallback:* The engine catches the `401 Unauthorized` HTTP error. It suspends execution and triggers a UI Intent to launch the Google Sign-In flow, while EUNICE speaks: "Sir, I have lost connection to your email. Please re-authenticate on the screen."
