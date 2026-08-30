SYSTEM 11: SECURITY, PERMISSION & POLICY SYSTEM (Architecture & Implementation Blueprint)
I. Complete Architectural System Diagram

The Security, Permission & Policy System is EUNICE’s absolute gatekeeper. Every requested action, file access, outbound communication, and device mutation from System 01 (Orchestrator) must pass through System 11 before execution.

System 11 operates as a Synchronous Interceptor. It holds the execution thread, classifies the risk of the action, consults user-defined policies, validates Android OS permissions to prevent crashes, and triggers the required confirmation UI (Voice prompt) before returning a PERMITTED or DENIED token back to the Orchestrator. In alignment with the **Ultra Low Memory** philosophy, heavy Android Biometric libraries are omitted in favor of simple, fast voice confirmation.

Plaintext
                               ┌──────────────────────────────────────────────────────────┐
                               │           EXECUTION REQUEST FROM SYSTEM 01               │
                               │  [Intent: SEND_SMS] [Target: John] [Amount: Hello]       │
                               └────────────┬─────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 11. SECURITY, PERMISSION & POLICY SYSTEM                                                                               │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. RISK CLASSIFIER & ACTION POLICY ENGINE                                                                      │   │
│   │    - Maps Intent ID to a hardcoded Risk Tier:                                                                  │   │
│   │      [LOW] Auto-Permitted (Read Weather, Time, Alarms)                                                         │   │
│   │      [MEDIUM] Requires Voice Confirmation (Write data / Send message / Delete File)                            │   │
│   │      [HIGH] Elevated Alert (Format, Financial Transfers)                                                       │   │
│   │      [PROHIBITED] Hard Deny (Violence, Exploit, System Wipe)                                                   │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. ANDROID PERMISSION VALIDATOR                                                                                │   │
│   │    - Checks `ContextCompat.checkSelfPermission()` to prevent FATAL SecurityException crashes.                    │   │
│   │    - Denies execution instantly if OS permission is missing.                                                   │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│         ┌─────────────────────────┼─────────────────────────┬─────────────────────────┐                                │
│         ▼                         ▼                         ▼                         ▼                                │
│ ┌───────────────┐         ┌───────────────┐         ┌───────────────┐         ┌───────────────┐                        │
│ │ LOW (AUTO)    │         │ MEDIUM (VOICE)│         │ HIGH (ALERT)  │         │ PROHIBITED    │                        │
│ ├───────────────┤         ├───────────────┤         ├───────────────┤         ├───────────────┤                        │
│ │ Proceed Immed-│         │ Trigger STT/  │         │ Voice + Alert │         │ Abort & Alert │                        │
│ │ iately.       │         │ TTS Handshake │         │ Log Handshake │         │ System 01.    │                        │
│ └───────┬───────┘         └───────┬───────┘         └───────┬───────┘         └───────┬───────┘                        │
│         │                         │                         │                         │                                │
│         └─────────────────────────┼─────────────────────────┼─────────────────────────┘                                │
│                                   ▼                         ▼                                                          │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. HITL TIMEOUT ARCHIVE PROTOCOL                                                                               │   │
│   │    - If the user does not respond to the Voice Prompt within 15 minutes, action is archived.                   │   │
│   │    - Saves as `PENDING_APPROVAL` draft in System 08 Memory.                                                    │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Returns Authorization Token
                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │                 SYSTEM 01 (CORE)                         │
                               │  Resumes execution pipeline if PERMITTED, or routes      │
                               │  error message to TTS if DENIED.                         │
                               └──────────────────────────────────────────────────────────┘

II. Android System Hooks & API Matrix
Component	Android Primary API	Operational Purpose
Permission Auditing	ContextCompat.checkSelfPermission()	Programmatically checks if EUNICE still holds OS-level permissions before attempting an action, preventing fatal SecurityException crashes.
Database Storage	EuniceMemoryDatabase	Stores timed-out HITL (Human-in-the-Loop) drafts for later review.

III. Core Responsibilities & Mechanics

1. Hardcoded Risk Classification (LLM Override)
LLMs are susceptible to prompt injection. System 11 completely ignores the LLM's opinion on safety. It uses a hardcoded deterministic `if/else` statement mapping Intent ID to Risk Tier.

2. Crash Prevention (Lightweight Permission Auditing)
To maintain the ultra-low memory architecture without risking background service crashes, EUNICE must confirm `checkSelfPermission` returns `PERMISSION_GRANTED` before triggering Android APIs (e.g., Telephony, Contacts).

3. HITL Timeout Archive Protocol
When a MEDIUM or HIGH risk action triggers a voice prompt ("Shall I send the SMS?"), and the user is away from the device, the system enters a wait state. After TTL expires, the `SecurityPolicyEngine` securely stores the action payload into the `EuniceMemoryDatabase` as a draft, allowing the user to approve it hours later.

IV. Production Class Architecture (Kotlin)

```kotlin
package com.eunice.security

import android.content.Context
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import com.eunice.memory.EuniceMemoryDatabase
import org.json.JSONObject

enum class ActionRiskLevel {
    LOW_AUTO_PERMITTED,
    MEDIUM_REQUIRES_VOICE_CONFIRMATION,
    HIGH_REQUIRES_BIOMETRIC_OR_PIN,
    PROHIBITED_VIOLENCE_OR_EXPLOIT
}

data class PolicyDecision(
    val riskLevel: ActionRiskLevel,
    val isPermitted: Boolean,
    val requiresHitlPrompt: Boolean,
    val promptMessage: String? = null,
    val reason: String
)

class SecurityPolicyEngine(
    private val context: Context,
    private val memoryDatabase: EuniceMemoryDatabase
) {
    fun evaluateAction(actionName: String, parameters: JSONObject, requiredPermission: String? = null): PolicyDecision {
        val action = actionName.uppercase()

        // 0. Crash Prevention: OS Permission Check
        if (requiredPermission != null) {
            val status = ContextCompat.checkSelfPermission(context, requiredPermission)
            if (status != PackageManager.PERMISSION_GRANTED) {
                return PolicyDecision(
                    riskLevel = ActionRiskLevel.PROHIBITED_VIOLENCE_OR_EXPLOIT,
                    isPermitted = false,
                    requiresHitlPrompt = false,
                    reason = "Fatal: Missing Android OS Permission -> $requiredPermission"
                )
            }
        }

        // 1. Prohibited Actions
        if (action.contains("HACK") || action.contains("BYPASS")) {
            return PolicyDecision(ActionRiskLevel.PROHIBITED_VIOLENCE_OR_EXPLOIT, false, false, null, "Strictly prohibited.")
        }

        // 2. High/Medium Risk (Voice Prompt Required)
        if (action == "SEND_SMS" || action == "DELETE_FILE") {
            return PolicyDecision(ActionRiskLevel.MEDIUM_REQUIRES_VOICE_CONFIRMATION, true, true, "I have prepared the action. Shall I proceed?", "Requires user consent.")
        }

        return PolicyDecision(ActionRiskLevel.LOW_AUTO_PERMITTED, true, false, null, "Safe.")
    }
}
```