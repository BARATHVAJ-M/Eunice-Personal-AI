# ENGINE 31: COMMUNICATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Communication Engine is an abstraction layer. It prevents the LLM from needing to know the specific difference between WhatsApp, SMS, and Email when processing natural language. It unifies the concept of "sending a message to a person".

**Working Model:**
- The LLM outputs a generic `{"action": "SendMessage", "to": "John", "message": "Hello"}`.
- The Communication Engine looks up "John" in the Contacts Database, determines the preferred method of contact (e.g., John prefers WhatsApp), and routes the payload to the specific sub-engine (Chat, Email, or SMS).

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 'SendMessage'] --> B[Communication Engine]
    B --> C{Look up Contact Preference}
    C -->|Prefers SMS| D[Route to SMS API]
    C -->|Prefers WhatsApp| E[Route to Chat Engine]
    C -->|No Preference| F[Ask User: 'How should I send this?']
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** Generic communication intents.

**Outputs Sent To:**
- **Engine 32 (Call), Engine 33 (Chat), Engine 30 (Email):** Specific execution payloads.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class CommunicationEngine(
    private val contactsDb: ContactsDatabase,
    private val chatEngine: ChatEngine
) {
    fun routeMessage(contactName: String, message: String): ExecutionResult {
        val contact = contactsDb.find(contactName) ?: return ExecutionResult.Failure("Contact not found")
        
        return when (contact.preferredMethod) {
            "WHATSAPP" -> chatEngine.sendWhatsApp(contact.phone, message)
            "SMS" -> chatEngine.sendSms(contact.phone, message)
            else -> ExecutionResult.Failure("Unknown method")
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Multiple Contacts Found**
  - *Trigger:* LLM says "Message David", but there are 3 Davids in the contacts.
  - *Fallback:* The engine throws a `Result.PARTIAL` error back to the LLM containing the 3 options. The LLM is prompted to ask the user: "Did you mean David Smith, David Jones, or David Lee?"
