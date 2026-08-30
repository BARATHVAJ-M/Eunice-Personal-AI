ARCHITECTURE EXTENSION: HITL TIMEOUT & DELEGATION PROTOCOL
I. The HITL Timeout Architecture Flow
This protocol intercepts the execution FSM inside System 01. If a user does not respond to a System 10 authorization request (Voice/Notification) within a defined TTL (Time-To-Live), the system forcefully purges the action from active RAM and dumps it into System 04 (Notes) as a passive draft.

Plaintext
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ SYSTEM 01: MULTI-STEP DAG EXECUTION (Suspended)                                                │
│ Action: "Send SMS to John: 'I will be late'"                                                   │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ SYSTEM 10: USER PROMPT (Timer Started: e.g., 15 Minutes)                                       │
│ "Should I send the message to John?" (Dispatched via Notification or TTS)                      │
└───────┬───────────────────────────────────────────────┬────────────────────────────────────────┘
        │                                               │
        ▼ [USER APPROVES]                               ▼ [TIMER EXPIRES - NO RESPONSE]
┌───────────────────────────────┐               ┌────────────────────────────────────────────────┐
│ SYSTEM 05 / 03: EXECUTE       │               │ 1. SYSTEM 01: FSM DESTROYS PENDING ACTION      │
│ Action fires successfully.    │               │    - Coroutine cancelled. DAG branch purged.   │
└───────────────────────────────┘               │                                                │
                                                │ 2. SYSTEM 04: SAVE TO NOTES / TASKS            │
                                                │    - Converts the intent into a draft note.    │
                                                │                                                │
                                                │ 3. SYSTEM 08: LOG TO MEMORY                    │
                                                │    - "User missed SMS approval for John."      │
                                                └───────────────────────┬────────────────────────┘
                                                                        │
                                                                        ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ LATER USER INTERACTION                                                                         │
│ User: "Did I miss anything?" OR User clicks the saved draft in their Notes app.                │
│ EUNICE: "You had a pending message to John. Should I start that action again?"                 │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
II. Kotlin Implementation Blueprint
This extension adds a withTimeout wrapper to the FSM Execution Loop in System 01 and routes the fallback to System 04.

1. Updated Authorization Result (Extends System 11 Models)
We add a Timeout state to the previously defined AuthorizationResult.

Kotlin
// In com.eunice.security.models.SecurityModels.kt
sealed class AuthorizationResult {
    object Permitted : AuthorizationResult()
    data class RequiresVoiceConfirmation(val promptMessage: String, val timeoutMs: Long) : AuthorizationResult()
    object RequiresBiometric : AuthorizationResult()
    data class Denied(val reason: String) : AuthorizationResult()
    object TimeoutExpired : AuthorizationResult() // <-- NEW: Handles missed HITL prompts
}
2. The Timeout FSM Execution Loop (Extends System 01 Orchestrator)
This logic replaces the standard execution wait block in EuniceCoreService.kt.

Kotlin
package com.eunice.core.engine

import android.util.Log
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.withTimeout
import com.eunice.organization.data.NoteEntity
import com.eunice.organization.data.NoteDao

class HitlExecutionEngine(private val noteDao: NoteDao) {

    suspend fun executeWithHitlTimeout(
        intentId: String, 
        payload: String, 
        timeoutDurationMs: Long = 900000L // Default 15 minutes
    ) {
        try {
            // Suspend the FSM and wait for user Boolean (Y/N) from System 10 Notification/Voice
            val userApproved = withTimeout(timeoutDurationMs) {
                waitForUserApproval() 
            }

            if (userApproved) {
                Log.i("EUNICE_HITL", "User approved action. Resuming execution.")
                executeAction(intentId, payload)
            } else {
                Log.i("EUNICE_HITL", "User explicitly denied action. Terminating DAG.")
                // Discard completely.
            }

        } catch (e: TimeoutCancellationException) {
            // TIMEOUT REACHED - USER DID NOT RESPOND
            Log.w("EUNICE_HITL", "HITL Timeout expired for $intentId. Destroying active task.")
            
            // 1. Destroy active task (Handled automatically by Coroutine cancellation)
            
            // 2. Archive to System 04 (Notes) for later manual review
            archiveActionToNotes(intentId, payload)
        }
    }

    private suspend fun archiveActionToNotes(intentId: String, payload: String) {
        val missedActionNote = NoteEntity(
            id = "draft_${System.currentTimeMillis()}",
            title = "Pending Action: $intentId",
            content = "EUNICE prepared the following action but it was not approved in time:\n\n$payload\n\nAsk EUNICE to 'resume pending actions' to execute this.",
            category = "Draft Actions"
        )
        
        noteDao.insertNote(missedActionNote)
        Log.i("EUNICE_HITL", "Action converted to Note draft successfully.")
    }

    private suspend fun waitForUserApproval(): Boolean {
        // Implementation that binds to System 10 Notification Action buttons or Voice STT
        // Returns True if "Yes", False if "No".
        return true 
    }
    
    private fun executeAction(intentId: String, payload: String) {
        // Pass back to System 05 or System 03 for native execution
    }
}
III. How This Protects Your Architecture
By implementing this specific protocol, you achieve three critical safety metrics:

Zero State Leakage (No Zombie Tasks): In Android, if a background task waits indefinitely for a user, the OS will eventually crash the app due to thread exhaustion. withTimeout safely destroys the coroutine, freeing up device RAM immediately.

Deterministic Restart: Because the action is physically saved into the notes SQLite database in System 04, EUNICE does not have to "remember" what it was trying to do using an unreliable LLM context window. When you approve it later, System 01 just reads the note and generates a brand new FSM execution tree from scratch.

Audit Transparency: If EUNICE starts doing things in the background while you are asleep, you will wake up to a categorized list of "Draft Actions" in your notes, allowing you to explicitly see how the AI is attempting to assist you and tune its behavior.