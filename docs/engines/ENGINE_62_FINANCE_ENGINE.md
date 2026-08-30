# ENGINE 62: FINANCE ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Parses incoming bank SMS messages and emails to maintain a localized, offline ledger of the user's spending habits. 

**Working Model:**
- Acts as a silent listener hooked into Engine 09 (Notification Engine).
- Regex-matches transactions (e.g., "Rs. 500 debited").
- Completely offline for maximum security.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 09 Notification] --> B{Finance Engine}
    B -->|Regex: 'debited/spent'| C[Extract Amount & Merchant]
    B -->|No Match| D[Discard]
    C --> E[Insert into SQLite Ledger]
    
    F[User: 'How much did I spend?'] --> G[Query SQLite Ledger]
    G --> H[Return sum to LLM]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 09:** SMS/App notifications.

**Outputs Sent To:**
- **System 08 (Memory):** Dedicated Financial SQLite tables.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
@Entity
data class TransactionRecord(
    val amount: Double,
    val merchant: String,
    val date: Long,
    val isDebit: Boolean
)

class FinanceEngine {
    private val debitRegex = Regex("(?i)(debited|spent|paid).*?(\\d+\\.?\\d*)")

    fun processNotification(text: String, packageName: String) {
        val match = debitRegex.find(text)
        if (match != null) {
            val amount = match.groupValues[2].toDoubleOrNull() ?: return
            // Save to DB
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Inaccurate Parsing**
  - *Trigger:* Bank changes their SMS format.
  - *Fallback:* The Regex fails, meaning the transaction isn't logged. To prevent total failure, EUNICE should periodically ask the user to verify large transactions or provide a UI view to manually correct the ledger.
