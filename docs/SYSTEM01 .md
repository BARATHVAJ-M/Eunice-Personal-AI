Here is the complete architectural design and real-world implementation plan for System 01: EUNICE CORE / ORCHESTRATOR.The Orchestrator operates as a Deterministic Finite State Machine (FSM) running inside an un-killable Android Foreground Service. It does not perform device interactions or execute database operations directly; instead, it receives raw user inputs, interprets intents, verifies security/context policies, routes tasks to specialized subsystems, and coordinates multi-step execution loops.I. Complete Architectural System Diagram                               ┌──────────────────────────────────────────────────────────┐
                               │                    USER INPUT SOURCES                    │
                               │  [Voice Stream (STT)] [Text Prompt] [System Trigger]     │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │
                                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 01. EUNICE CORE / ORCHESTRATOR (Foreground Service: EuniceCoreService)                                                  │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. INPUT INTAKE & NORMALIZATION ENGINE                                                                         │   │
│   │    - Standardizes incoming events into a unified `UserRequest` data model                                      │   │
│   └───────────────────────────────────────────────┬────────────────────────────────────────────────────────────────┘   │
│                                                   │                                                                    │
│                                                   ▼                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. THREE-TIER ROUTING ENGINE (Zero-LLM Optimized)                                                              │   │
│   │                                                                                                                │   │
│   │   ┌──────────────────────────────────────────────┐        ┌────────────────────────────────────────────────┐   │   │
│   │   │ TIER 1: Zero-LLM APU (Regex/ML Kit)          │ ──────►│ Matched? Execute immediately via API.          │   │   │
│   │   │ Latency: < 5ms | RAM: ~5MB                   │        │ (e.g., "Set alarm for 7 AM", "Turn on WiFi")   │   │   │
│   │   └──────────────────────┬───────────────────────┘        └────────────────────────────────────────────────┘   │   │
│   │                          │ No Match                                                                            │   │
│   │                          ▼                                                                                     │   │
│   │   ┌──────────────────────────────────────────────┐        ┌────────────────────────────────────────────────┐   │   │
│   │   │ TIER 2: Script / Agent Layer                 │ ──────►│ Matched? Fetch JSON & TTS API Response         │   │   │
│   │   │ Latency: ~50ms | RAM: ~10MB                  │        │ (e.g., "Is it going to rain today?")           │   │   │
│   │   └──────────────────────┬───────────────────────┘        └────────────────────────────────────────────────┘   │   │
│   │                          │ No Match (Complex Query)                                                            │   │
│   │                          ▼                                                                                     │   │
│   │   ┌──────────────────────────────────────────────┐                                                             │   │
│   │   │ TIER 3: Heavy LLM Wake-Up (Llama/Qwen)       │ ──────► Parses Intent Token + Dynamic Structured JSON Slots  │   │   │
│   │   │ Latency: ~500ms | RAM: 1GB+ (Cold Storage)   │        (e.g., "Draft a polite email to John about...")      │   │   │
│   │   └──────────────────────────────────────────────┘                                                             │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. CONTEXT & POLICY GATEKEEPER                                                                                 │   │
│   │    - Interrogates System 09 (Context)  ──► [Is user driving? Is phone silent?]                                 │   │
│   │    - Interrogates System 11 (Security) ──► [Is task allowed? Requires Biometric / Confirmation?]               │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │ Approved                                                                           │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 4. FINITE STATE MACHINE (FSM) TASK EXECUTION ENGINE                                                            │   │
│   │                                                                                                                │   │
│   │    [State: IDLE] ──► [PARSING] ──► [CHECKING_POLICIES] ──► [EXECUTING_STEP] ──► [SYNTHESIZING_RESPONSE]       │   │
│   │                                                                 │                                              │   │
│   │                                                                 ▼                                              │   │
│   │                                                ┌────────────────────────────────┐                              │   │
│   │                                                │ Multi-Step DAG Planner          │                              │   │
│   │                                                │ Builds Directed Acyclic Graph  │                              │   │
│   │                                                └────────────────┬───────────────┘                              │   │
│   └─────────────────────────────────────────────────────────────────┼──────────────────────────────────────────────┘   │
                                                                      │
                                                                      │ Dispatch Execution
                                                                      ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ SUBSYSTEM DISPATCHER INTERFACES (Android IPC / Kotlin SharedFlows)                                                     │
│                                                                                                                        │
│  ├──► System 03: Communication      ──► [Send SMS, Reply WhatsApp, Read Callers]                                     │
│  ├──► System 04: Organization       ──► [Set Alarms, Create Calendar Events, Push Reminders]                          │
│  ├──► System 05: Device Control     ──► [Accessibility Taps, Launch Apps, Adjust System Volume]                        │
│  ├──► System 06: Personal Data      ──► [Search Gallery Metadata, Query Local Files]                                   │
│  ├──► System 07: Internet & Media   ──► [Scrape Web Text, Query Maps, Control Media Player]                            │
│  └──► System 08: Knowledge & Memory ──► [Perform Local Vector RAG, Fetch User Preferences]                            │
└──────────────────────────────────────────────┬─────────────────────────────────────────────────────────────────────────┘
                                               │
                                               │ Return Tool Execution Result
                                               ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 01. EUNICE CORE / ORCHESTRATOR (Response Synthesis Loop)                                                                │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 5. RESULT AGGREGATOR & RESPONSE GENERATOR                                                                      │   │
│   │    - Validates if target outcome was reached.                                                                  │   │
│   │    - Formats payload into natural text.                                                                        │   │
│   │    - Sends output to System 02 (TTS Engine) or displays OS HUD Notification.                                  │   │
│   └────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
II. Subsystem Data Flow & MechanicsThe Orchestrator works through 6 distinct processing phases for every request:1. Request Normalization PhaseRegardless of how an event originates (Voice via STT, typed UI prompt, or an incoming SMS system broadcast), the Orchestrator wraps it into an immutable Kotlin data class:Kotlindata class UserRequest(
    val id: String = UUID.randomUUID().toString(),
    val rawInput: String,
    val origin: InputOrigin, // VOICE, TEXT, NOTIFICATION, SYSTEM_EVENT
    val timestamp: Long = System.currentTimeMillis()
)
2. Three-Tier Routing Mechanics
To absolutely minimize RAM usage and preserve battery life, input evaluation uses a strict escalation pattern (See SYSTEM 16 for detailed optimization rules):

Tier 1: Zero-LLM APU (Regex & ML Kit): Checks the input string against compiled regular expressions and native Entity Extractors (Dates/Times). If a match occurs (e.g., "set alarm 7am" -> INTENT_ALARM_SET), it executes via pure Android APIs. Execution latency is < 5 milliseconds. RAM: ~5MB.

Tier 2: Script / Agent Layer: For simple queries requiring external data (e.g., Weather, News, basic Math), lightweight Kotlin scripts are executed. Resulting JSON is converted to text using hardcoded templates. The LLM is bypassed. Latency: ~50ms. RAM: ~10MB.

Tier 3: Heavy LLM Wake-Up (Semantic Router): If Tiers 1 and 2 fail, the system wakes up System 02's LLM from cold storage. The query is parsed into a structured JSON schema:
JSON
{
  "intent": "CREATE_COMPLEX_PLAN",
  "confidence": 0.96,
  "slots": {
    "task_name": "Email boss",
    "context": "Apologize for being late based on calendar"
  },
  "requires_multistep": true
}
Immediately after generation, the LLM is forcefully unmapped from RAM to prevent thermal throttling.
3. Policy & Context Enforcement GateBefore executing any tool, the Orchestrator pauses to verify two crucial runtime conditions:Context Check (System 09): Am I allowed to speak or display this right now? (e.g., If RINGER_MODE == SILENT, divert output from TTS to a passive notification).Security Verification (System 11): Is this action permitted?LOW_RISK (e.g., Reading weather) $\rightarrow$ Execute instantly.MEDIUM_RISK (e.g., Replying to a chat) $\rightarrow$ Require voice confirmation ("Should I send this message?").HIGH_RISK (e.g., Deleting files or transferring money) $\rightarrow$ Require System Biometric Authentication.4. Task State Machine (FSM) & Multi-Step DAG PlanningFor simple queries, execution is direct. For complex tasks (e.g., "Research today's weather in Chennai and text it to John"), the Orchestrator constructs a Directed Acyclic Graph (DAG):[Node 1: System 07 - Fetch Weather("Chennai")]
                   │
                   ▼ (Output: "32°C, Sunny")
[Node 2: System 06 - Resolve Contact("John")]
                   │
                   ▼ (Output: "+91 9876543210")
[Node 3: System 03 - Compose SMS(Recipient, WeatherText)]
                   │
                   ▼
[Node 4: System 11 - Ask User Confirmation ("Send SMS?")]
                   │
                   ▼ (User says "Yes")
[Node 5: System 03 - Execute Send()]
III. Production Class Architecture & Code Blueprint (Android/Kotlin)Here is the exact structural design for building System 01 on Android.1. FSM Core StatesKotlinsealed class OrchestratorState {
    object Idle : OrchestratorState()
    data class InputReceived(val request: UserRequest) : OrchestratorState()
    data class Routing(val request: UserRequest) : OrchestratorState()
    data class ValidatingPolicy(val intent: SystemIntent) : OrchestratorState()
    data class ExecutingTask(val activeStep: TaskStep, val progress: Int) : OrchestratorState()
    data class AwaitingUserConfirmation(val prompt: String, val pendingStep: TaskStep) : OrchestratorState()
    data class SynthesizingResponse(val rawResult: Any) : OrchestratorState()
    data class Error(val reason: String) : OrchestratorState()
}
2. Intent & Tool Contract DefinitionsKotlinsealed class SystemIntent(open val id: String) {
    data class DeviceControl(override val id: String, val action: String) : SystemIntent(id)
    data class CreateReminder(override val id: String, val title: String, val timeMs: Long) : SystemIntent(id)
    data class PerformRAGQuery(override val id: String, val query: String) : SystemIntent(id)
    data class SendMessage(override val id: String, val recipient: String, val body: String) : SystemIntent(id)
    data class MultiStepPlan(override val id: String, val steps: List<TaskStep>) : SystemIntent(id)
}

data class TaskStep(
    val stepId: Int,
    val targetSubsystemId: Int, // System 03 to 08
    val commandPayload: String,
    val reliesOnStepId: Int? = null
)
3. Orchestrator Service Implementation (EuniceCoreService.kt)Kotlinpackage com.eunice.core

import android.app.Service
import android.content.Intent
import android.os.IBinder
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

class EuniceCoreService : Service() {

    private val serviceScope = CoroutineScope(Dispatchers.Default + SupervisorJob())
    
    private val _orchestratorState = MutableStateFlow<OrchestratorState>(OrchestratorState.Idle)
    val orchestratorState: StateFlow<OrchestratorState> = _orchestratorState

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Keeps service foreground to prevent Android Low Memory Killer (LMK) termination
        startForeground(NOTIFICATION_ID, buildForegroundNotification())
        return START_STICKY
    }

    fun processRequest(request: UserRequest) {
        serviceScope.launch {
            _orchestratorState.value = OrchestratorState.InputReceived(request)
            
            // Step 1: Fast-Path Deterministic Check
            val fastPathIntent = FastPathRouter.match(request.rawInput)
            val finalIntent = fastPathIntent ?: SemanticRouter.parse(request.rawInput)

            // Step 2: Security & Policy Audit
            _orchestratorState.value = OrchestratorState.ValidatingPolicy(finalIntent)
            val isAllowed = PolicyEngine.checkPermission(finalIntent)

            if (!isAllowed) {
                _orchestratorState.value = OrchestratorState.Error("Action rejected by Security Policy.")
                return@launch
            }

            // Step 3: Execution Loop
            executeIntent(finalIntent)
        }
    }

    private suspend fun executeIntent(intent: SystemIntent) {
        when (intent) {
            is SystemIntent.DeviceControl -> {
                _orchestratorState.value = OrchestratorState.ExecutingTask(TaskStep(1, 5, intent.action), 100)
                DeviceControlDispatcher.dispatch(intent)
            }
            is SystemIntent.MultiStepPlan -> {
                intent.steps.forEachIndexed { index, step ->
                    _orchestratorState.value = OrchestratorState.ExecutingTask(step, (index + 1) * 100 / intent.steps.size)
                    SubsystemBridge.executeStep(step)
                }
            }
            else -> { /* Dispatch to other subsystems */ }
        }
        _orchestratorState.value = OrchestratorState.Idle
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        serviceScope.cancel()
    }

    companion object {
        private const val NOTIFICATION_ID = 1001
    }
}
IV. Step-by-Step Implementation RoadmapBuilding System 01 requires a structured 4-week development process:┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: SERVICE FOUNDATION & IPC SETUP (Days 1–5)                                             │
│ - Create `EuniceCoreService` as a persistent Android Foreground Service.                       │
│ - Implement Android Kotlin `StateFlow` observers to publish system states to the UI/HUD.      │
│ - Establish internal IPC channels (Kotlin Coroutine Channels / SharedFlows) to Subsystems.  │
└───────────────────────────────────────────────┬────────────────────────────────────────────────┘
                                                │
                                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: ROUTING ENGINE IMPLEMENTATION (Days 6–12)                                             │
│ - Build the `FastPathRouter` class with regex patterns for system controls.                     │
│ - Integrate System 02 LLM endpoint to handle structured JSON schema extraction.                │
│ - Implement the Intent Parser fallback logic.                                                 │
└───────────────────────────────────────────────┬────────────────────────────────────────────────┘
                                                │
                                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: POLICY INTERCEPTOR & DAG PLANNER (Days 13–19)                                         │
│ - Build the Policy Check Interceptor interface linking System 01 to System 11.               │
│ - Implement the DAG Task Planner engine to split complex prompts into sequential steps.       │
│ - Design the Biometric / User Prompt callback loop for high-risk actions.                      │
└───────────────────────────────────────────────┬────────────────────────────────────────────────┘
                                                │
                                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: AGGREGATION & ROBUSTNESS HARNESS (Days 20–25)                                         │
│ - Implement result aggregation logic to synthesize tool outputs into human-readable text.   │
│ - Build crash recovery mechanisms (state persistence via Room Database).                      │
│ - Optimize cold-start latency to < 100ms.                                                      │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
V. Failure Recovery & Optimization Protocols1. Crashes & State RecoveryProblem: The Android OS kills the Orchestrator service during heavy RAM pressure.Solution: Maintain a persistent transaction log using an embedded Room Database (orchestrator_journal). When EuniceCoreService restarts, it queries the database for interrupted steps and resumes execution safely from the last verified node.2. Preventing Deadlocks in Tool ExecutionProblem: A subsystem (e.g., Accessibility screen automation in System 05) gets stuck because an expected app button fails to appear.Solution: Every tool call dispatched by the Orchestrator enforces a strict timeout wrapper (withTimeout(8000ms)). If a subsystem fails to respond within 8 seconds, the Orchestrator cancels the job, notifies the user, and releases held system resources.3. RAM Footprint OptimizationProblem: Keeping state and history in memory depletes phone RAM.Solution: System 01 remains strictly stateless regarding deep knowledge. It stores only active FSM states and small JSON tokens. Historic conversation context and document chunks reside exclusively in System 08 (Knowledge & Memory), fetched on demand and released immediately after intent processing.

VI. Startup Sequence & Cold-Start Latency Budget
To guarantee a cold-start latency of < 100ms, EUNICE employs a strict lazy-loading manifestation sequence. 
1. **Guaranteed Immediate Startup (Foreground Service):**
   - System 01 (Orchestrator FSM)
   - Engine 05 (Wake Word - C++ bound instantly)
   - System 12 (Event Bus / Broadcast Receivers)
2. **Lazy Loaded on First Trigger (Asynchronous):**
   - Engine 01 (Core LLM inference) — Loaded into RAM only upon Tier 3 escalation.
   - System 11 (Security Engine) — Instantiated only when action verification is required.
   - Engine 09 (Notification Engine) — Bounds to OS when permission granted, sleeps until notification arrives.
3. **Budget Constraint:**
   - Total immediate startup sequence MUST NOT exceed 100ms (Android Binder initialization + core memory allocation). Any component exceeding 15ms initialization time must be moved to the lazy-load queue.