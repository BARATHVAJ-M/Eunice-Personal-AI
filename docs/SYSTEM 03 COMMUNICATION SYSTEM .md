SYSTEM 03: COMMUNICATION SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Communication System sits directly between Android's raw communication frameworks (Notifications, Telephony, Messaging APIs) and the rest of EUNICE. It is completely decoupled from decision-making: it ingests incoming raw signals, converts them into standard data models, forwards them to System 10 (Attention Engine) for priority scoring, and executes outbound replies approved by System 11 (Security Policy).Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │                 INCOMING SYSTEM SIGNALS                  │
                               │  [Incoming Call] [SMS Received] [App Notification]       │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │
                                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 03. COMMUNICATION SYSTEM                                                                                               │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. INBOUND INTERCEPTION LAYER                                                                                  │   │
│   │                                                                                                                │   │
│   │   ┌───────────────────────────┐    ┌───────────────────────────┐    ┌───────────────────────────┐              │   │
│   │   │ NotificationListener      │    │ TelephonyCallback         │    │ SMS BroadcastReceiver     │              │   │
│   │   │ Intercepts app shade      │    │ Monitors call state       │    │ Captures incoming SMS     │              │   │
│   │   └─────────────┬─────────────┘    └─────────────┬─────────────┘    └─────────────┬─────────────┘              │   │
│   └─────────────────┼────────────────────────────────┼────────────────────────────────┼────────────────────────────┘   │
│                     │                                │                                │                                │
│                     ▼                                ▼                                ▼                                │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. EXTRACTION & PARSING ENGINE                                                                                 │   │
│   │    - Extracts sender, timestamp, body text, and target app package ID.                                         │   │
│   │    - Extracts `PendingIntent` and `RemoteInput` targets from Notification actions for direct background reply.    │   │
│   └───────────────────────────────────────────────┬────────────────────────────────────────────────────────────────┘   │
│                                                   │                                                                    │
│                                                   ▼                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. UNIFIED COMMUNICATION PAYLOAD GENERATOR                                                                     │   │
│   │    - Wraps raw metadata into `CommunicationEvent` domain model.                                                │   │
│   └───────────────────────────────────────────────┬────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────┘
                                                    │
                                                    │ Passes to System 10 (Attention Engine) & System 01 (Orchestrator)
                                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │          SYSTEM 10 (ATTENTION) & SYSTEM 01 (CORE)        │
                               │  Evaluates priority, checks status, decides if/how to    │
                               │  notify user or formulate an automated reply.            │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │
                                                            │ Outbound Dispatch Command (e.g., Send SMS/Reply)
                                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 03. COMMUNICATION SYSTEM (OUTBOUND DISPATCH)                                                                           │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 4. OUTBOUND DISPATCH & EXECUTION ENGINE                                                                        │   │
│   │    - Route A: Native API Dispatch (`SmsManager` for native SMS, `TelephonyManager` for calls).                │   │
│   │    - Route B: Direct Notification Action (`RemoteInput` bundle injection for WhatsApp, Signal, Telegram).    │   │
│   │    - Route C: Fallback to System 05 (Accessibility UI Automation if no direct API/RemoteInput exists).        │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
II. Android System Hooks & API MatrixAndroid strictly gatekeeps communication protocols behind explicit permissions and specialized system services.ChannelAndroid Primary API / ServiceRequired System PermissionsInterception MethodOutbound Action StrategyNotificationsNotificationListenerServiceBIND_NOTIFICATION_LISTENER_SERVICEOverriding onNotificationPosted()Invoking extracted PendingIntent via RemoteInput bundleSMSSmsManager & BroadcastReceiverRECEIVE_SMS, SEND_SMS, READ_SMSListening to android.provider.Telephony.SMS_RECEIVEDNative SmsManager.sendTextMessage()Phone CallsTelephonyManager & TelecomManagerREAD_PHONE_STATE, READ_CALL_LOG, ANSWER_PHONE_CALLSRegistering TelephonyCallback / PhoneStateListenerTelecomManager.acceptRingingCall() or endCall()Instant Messaging (WhatsApp/Signal)Notification WearableExtender parsingBIND_NOTIFICATION_LISTENER_SERVICEExtracting active notification action listInjecting reply text into RemoteInput key (or System 05 fallback)EmailLocal IMAP/SMTP client or Gmail APIINTERNET, GET_ACCOUNTSPeriodic sync worker or push notification parserBackground SMTP client execution or Intent invocationIII. Core Responsibilities & Mechanics1. The Direct Reply Mechanism (RemoteInput Injection)The key to making EUNICE reply to third-party messaging apps (WhatsApp, Telegram, Signal) without physically opening the screen or using slow UI tapping is Notification Action Extraction.Most modern chat applications attach quick-reply capabilities to their Android notifications using RemoteInput. System 03 intercepts these notifications, extracts the exact RemoteInput payload key, attaches EUNICE's generated text response into an Intent Bundle, and fires the associated PendingIntent. The target app processes this as if the user typed into the OS quick-reply box.2. Speech-Driven Confirmation LoopBefore System 03 executes any outbound communication payload, it must interface with System 01 (Core) and System 11 (Security) to confirm user intent. The user flow follows a strict 3-way handshake:Plaintext[Incoming Message: John - "Are you free at 5?"]
       ↓
[EUNICE Voice Prompt via System 02 TTS]: "John asks if you are free at 5 PM. Should I reply?"
       ↓
[User Voice Input via System 02 STT]: "Tell him I'm busy, but free at 6."
       ↓
[EUNICE Draft Generation]: "I will send 'I am busy at 5, but free at 6' to John via WhatsApp. Confirm?"
       ↓
[User Voice Input]: "Yes, send it."
       ↓
[System 03 Execution]: Fires RemoteInput PendingIntent to WhatsApp
3. Inbound Event NormalizationTo prevent downstream modules from dealing with raw Android bundles, System 03 normalizes all communications into a standard domain data class.IV. Production Class Architecture (Kotlin)1. Normalized Domain ModelsKotlinpackage com.eunice.communication.models

import android.app.PendingIntent
import android.app.RemoteInput

enum class CommChannel {
    SMS, PHONE_CALL, WHATSAPP, TELEGRAM, SIGNAL, EMAIL, SYSTEM_NOTIFICATION
}

data class CommunicationEvent(
    val id: String,
    val senderName: String,
    val senderAddressOrNumber: String?,
    val messageBody: String,
    val timestamp: Long = System.currentTimeMillis(),
    val channel: CommChannel,
    val packageName: String?,
    val quickReplyPayload: QuickReplyPayload? = null
)

data class QuickReplyPayload(
    val pendingIntent: PendingIntent,
    val remoteInput: RemoteInput,
    val resultKey: String
)
2. Inbound Interceptor Service (EuniceNotificationListener.kt)This service runs persistently in the background to capture notifications across all installed messaging applications.Kotlinpackage com.eunice.communication.services

import android.app.Notification
import android.app.RemoteInput
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import com.eunice.communication.models.CommChannel
import com.eunice.communication.models.CommunicationEvent
import com.eunice.communication.models.QuickReplyPayload

class EuniceNotificationListener : NotificationListenerService() {

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        super.onNotificationPosted(sbn)
        sbn?.let { parseNotification(it) }
    }

    private fun parseNotification(sbn: StatusBarNotification) {
        val packageName = sbn.packageName
        val extras = sbn.notification.extras

        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: return
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: return

        // Map app package to internal communication channel
        val channel = when (packageName) {
            "com.whatsapp" -> CommChannel.WHATSAPP
            "org.telegram.messenger" -> CommChannel.TELEGRAM
            "org.thoughtcrime.securesms" -> CommChannel.SIGNAL
            else -> CommChannel.SYSTEM_NOTIFICATION
        }

        // Search for background RemoteInput quick-reply actions
        val quickReplyPayload = extractQuickReplyAction(sbn.notification)

        val event = CommunicationEvent(
            id = sbn.key,
            senderName = title,
            senderAddressOrNumber = null,
            messageBody = text,
            channel = channel,
            packageName = packageName,
            quickReplyPayload = quickReplyPayload
        )

        Log.i("EUNICE_COMM", "Intercepted message from ${event.senderName} via ${event.channel}")
        
        // Forward event to System 10 (Attention Engine) for importance scoring
        CommunicationHub.publishInboundEvent(event)
    }

    private fun extractQuickReplyAction(notification: Notification): QuickReplyPayload? {
        val actions = notification.actions ?: return null

        for (action in actions) {
            val remoteInputs = action.remoteInputs ?: continue
            for (remoteInput in remoteInputs) {
                if (remoteInput.allowFreeFormInput) {
                    return QuickReplyPayload(
                        pendingIntent = action.actionIntent,
                        remoteInput = remoteInput,
                        resultKey = remoteInput.resultKey
                    )
                }
            }
        }
        return null
    }
}
3. Outbound Execution Engine (CommunicationDispatcher.kt)Handles dispatching messages natively or injecting replies into background app targets.Kotlinpackage com.eunice.communication.engine

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.telephony.SmsManager
import android.util.Log
import com.eunice.communication.models.CommunicationEvent

class CommunicationDispatcher(private val context: Context) {

    // 1. DISPATCH NATIVE SMS
    fun sendNativeSms(phoneNumber: String, message: String): Boolean {
        return try {
            val smsManager = context.getSystemService(SmsManager::class.java)
            smsManager.sendTextMessage(phoneNumber, null, message, null, null)
            Log.i("EUNICE_COMM", "SMS successfully dispatched to $phoneNumber")
            true
        } catch (e: Exception) {
            Log.e("EUNICE_COMM", "Failed to send SMS", e)
            false
        }
    }

    // 2. DISPATCH DIRECT REPLY (WhatsApp, Telegram, etc.)
    fun sendDirectReply(event: CommunicationEvent, replyText: String): Boolean {
        val payload = event.quickReplyPayload ?: run {
            Log.w("EUNICE_COMM", "No RemoteInput found for ${event.senderName}. Fallback required.")
            return false
        }

        return try {
            val intent = Intent()
            val bundle = Bundle()
            
            // Inject text into the extracted RemoteInput key
            bundle.putCharSequence(payload.resultKey, replyText)
            android.app.RemoteInput.addResultsToIntent(
                arrayOf(payload.remoteInput),
                intent,
                bundle
            )

            // Trigger the target application's background intent
            payload.pendingIntent.send(context, 0, intent)
            Log.i("EUNICE_COMM", "Direct reply successfully injected into ${event.packageName}")
            true
        } catch (e: Exception) {
            Log.e("EUNICE_COMM", "Failed to dispatch direct reply", e)
            false
        }
    }
}
4. SMS Interceptor BroadcastReceiver (SmsReceiver.kt)Kotlinpackage com.eunice.communication.receivers

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import com.eunice.communication.engine.CommunicationHub
import com.eunice.communication.models.CommChannel
import com.eunice.communication.models.CommunicationEvent

class SmsReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context?, intent: Intent?) {
        if (intent?.action == Telephony.Sms.Intents.SMS_RECEIVED_ACTION) {
            val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent)
            for (sms in messages) {
                val event = CommunicationEvent(
                    id = sms.timestampMillis.toString(),
                    senderName = sms.originatingAddress ?: "Unknown SMS Sender",
                    senderAddressOrNumber = sms.originatingAddress,
                    messageBody = sms.messageBody,
                    timestamp = sms.timestampMillis,
                    channel = CommChannel.SMS,
                    packageName = "com.android.messaging"
                )
                CommunicationHub.publishInboundEvent(event)
            }
        }
    }
}
V. Step-by-Step Implementation Roadmap  ┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: NOTIFICATION LISTENER & SMS RECEIVER (Week 1)                                        │
│ - Configure Android Manifest with required permissions (`BIND_NOTIFICATION_LISTENER_SERVICE`).│
│ - Build `EuniceNotificationListener` and register `SmsReceiver`.                              │
│ - Validate notification parsing across System UI shade messages.                               │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: REMOTEINPUT DIRECT-REPLY ENGINE (Week 2)                                              │
│ - Implement `RemoteInput` action extraction for incoming chat applications.                    │
│ - Build background execution loop to fire `PendingIntent` payloads without launching UI.       │
│ - Test background replies specifically on WhatsApp, Telegram, and Signal notifications.       │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: TELEPHONY & CALL CONTROL HOOKS (Week 3)                                               │
│ - Implement `TelephonyCallback` / `PhoneStateListener` for incoming call detection.            │
│ - Hook into `TelecomManager` to enable auto-answering or silent declination with SMS.          │
│ - Integrate TTS caller name identification via System 02.                                      │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: FALLBACKS & ATTENTION INTERFACE (Week 4)                                              │
│ - Connect inbound `CommunicationEvent` stream to System 10 (Attention Engine).                │
│ - Build fallback bridge to System 05 (Accessibility) when a message app lacks `RemoteInput`.   │
│ - Implement confirmation handshake rules with System 11 (Security Policy).                     │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
VI. Failure Recovery, Edge Cases & Constraints1. Handling Notification Listener DisconnectionProblem: Android occasionally unbinds the NotificationListenerService during low memory conditions or app updates, causing EUNICE to miss incoming communications.Solution: Implement a diagnostic check during app startup and periodic WorkManager tasks using NotificationManager.isNotificationListenerAccessGranted(). If the service is disconnected, programmatically toggle the PackageManager component state to force Android's OS service manager to re-bind EuniceNotificationListener.2. Handling Apps Without RemoteInputProblem: Some apps do not include quick-reply RemoteInput bundles in their notifications.Solution: When sendDirectReply() returns false, System 03 automatically constructs a fallback command and routes it to System 05 (Device & App Control System). System 05 launches the target app UI via Accessibility, locates the recipient chat, pastes the text, and clicks the send button programmatically.3. Android Permission Lifecycle ConstraintsProblem: Dangerous permissions (SEND_SMS, READ_CALL_LOG) can be revoked by the user or OS at any time.Solution: Before every execution, System 03 uses ContextCompat.checkSelfPermission() to verify permissions. If a permission is missing, it alerts System 01 to gracefully request re-authorization via an OS user interface prompt rather than throwing a security exception.