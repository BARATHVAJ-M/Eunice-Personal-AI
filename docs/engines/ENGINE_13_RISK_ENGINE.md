# ENGINE 13: RISK ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Risk Engine categorizes the destructive potential of every action EUNICE wants to take. While the LLM might hallucinate a command to "Delete all my photos", the Risk Engine sits as a hardcoded safeguard to catch and classify high-risk intents.

**Working Model:**
- Runs in Tier 1 (Zero-LLM).
- Categorizes intents into 3 tiers: `LOW_RISK`, `MEDIUM_RISK`, `HIGH_RISK`.
- Acts as a firewall before Engine 14 (Confirmation Engine).
- **CRITICAL SECURITY (PII FILTERING):** Scans all incoming and outgoing payloads to intercept and mask passwords, SSNs, or sensitive private data before it reaches memory or logs.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 selects Tool] --> B{Risk Engine Evaluation}
    B -->|Search Web / Play Music| C[LOW RISK: Execute instantly]
    B -->|Send SMS / Email| D[MEDIUM RISK: Requires Voice/UI Confirmation]
    B -->|Delete Files / Money| E[HIGH RISK: Requires Biometric Auth]
    C --> F[Tool Registry]
    D --> G[Engine 14 Confirmation Engine]
    E --> G
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM) or Engine 06 (Intent Router):** The intended Action Payload.

**Outputs Sent To:**
- **Engine 14 (Confirmation Engine):** If risk is Medium/High, it halts execution and passes state to the Confirmation Engine.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
enum class RiskLevel { LOW, MEDIUM, HIGH }

class RiskEngine {
    private val riskMap = mapOf(
        "BrowserTool" to RiskLevel.LOW,
        "MessageTool" to RiskLevel.MEDIUM,
        "FileDeleteTool" to RiskLevel.HIGH
    )

    fun evaluateRisk(toolName: String): RiskLevel {
        return riskMap[toolName] ?: RiskLevel.HIGH // Default to HIGH for safety
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Unknown Tool**
  - *Trigger:* A newly added Agent or Tool is missing from the hardcoded `riskMap`.
  - *Fallback:* The engine operates on a default-deny policy. Any unknown tool is automatically classified as `HIGH_RISK` and will trigger a strict user confirmation prompt before execution.
