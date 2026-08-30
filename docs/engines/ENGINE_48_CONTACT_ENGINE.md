# ENGINE 48: CONTACT ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Contact Engine parses the Android Contacts database. When the LLM says "Call Mom", it has no idea what "Mom's" phone number is. This engine resolves names to phone numbers and email addresses.

**Working Model:**
- Requires `READ_CONTACTS` permission.
- Performs fuzzy-matching against the OS `ContactsContract`.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Communication Engine] -->|'Mom'| B{Contact Engine}
    B --> C[Query ContactsContract.CommonDataKinds]
    C -->|Exact Match| D[Return +15551234567]
    C -->|Multiple Matches| E[Return List of options]
    C -->|No Match| F[Return Null]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 31 (Communication):** Passes names needing resolution.

**Outputs Sent To:**
- **Engine 31 / Engine 01:** Returns structured JSON containing names, phones, and emails.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
data class ContactDetails(val name: String, val phone: String?, val email: String?)

class ContactEngine(private val context: Context) {
    
    fun findContact(nameQuery: String): List<ContactDetails> {
        val results = mutableListOf<ContactDetails>()
        val uri = Uri.withAppendedPath(ContactsContract.Contacts.CONTENT_FILTER_URI, Uri.encode(nameQuery))
        
        // Query logic omitted for brevity. 
        // Must join with CommonDataKinds.Phone and Email tables.
        
        return results
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Permission Denied**
  - *Trigger:* The user has not granted `READ_CONTACTS`.
  - *Fallback:* Fails gracefully. Passes a specific error back so the Permission Engine (12) can intercept and prompt the user for access.
