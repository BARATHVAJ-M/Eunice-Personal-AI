# ENGINE 33: CHAT ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Chat Engine handles interacting with third-party messaging apps (WhatsApp, Telegram, SMS). Because Android strictly sandboxes apps, EUNICE cannot easily "click send" inside WhatsApp without Accessibility Services. 

**Working Model:**
- Primarily uses the `SmsManager` for direct SMS.
- For WhatsApp/Telegram, it uses Android `Intents` to open the app directly to the contact's chat, or utilizes Android Auto/WearOS notification reply hooks to reply silently in the background.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 31 Route] --> B{Chat Engine}
    B -->|SMS| C[SmsManager API]
    B -->|WhatsApp Reply| D[Notification Reply Action (WearOS Hook)]
    B -->|WhatsApp New| E[ACTION_VIEW Intent to api.whatsapp.com]
    C --> F[Background Send]
    D --> F
    E --> G[Opens UI, User must tap send]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 16 (Zero-LLM):** Fast-Path Quick Replies ("I'm busy").
- **Engine 31 (Communication):** Standard LLM drafted messages.

**Outputs Sent To:**
- **Android OS:** `SmsManager` or Intents.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class ChatEngine(private val context: Context) {
    
    fun sendSms(phoneNumber: String, message: String): Boolean {
        val smsManager = context.getSystemService(SmsManager::class.java)
        smsManager.sendTextMessage(phoneNumber, null, message, null, null)
        return true
    }

    fun openWhatsAppChat(phoneNumber: String, prefilledMessage: String) {
        // Strips '+' and spaces
        val cleanNumber = phoneNumber.replace(Regex("[^0-9]"), "")
        val intent = Intent(Intent.ACTION_VIEW).apply {
            data = Uri.parse("https://api.whatsapp.com/send?phone=$cleanNumber&text=${Uri.encode(prefilledMessage)}")
            flags = Intent.FLAG_ACTIVITY_NEW_TASK
        }
        context.startActivity(intent)
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Cannot send WhatsApp silently**
  - *Trigger:* Trying to initiate a completely new WhatsApp message without a prior notification to hook into.
  - *Fallback:* EUNICE cannot bypass the WhatsApp UI without root. The engine must fallback to opening the screen via Intent and prompting: "I have prepared the message, sir. Please tap send."
