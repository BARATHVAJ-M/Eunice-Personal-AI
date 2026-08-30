# ENGINE 51: MATH ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Small LLMs (1B - 4B parameters) are notoriously bad at arithmetic. The Math Engine acts as a calculator. When the LLM recognizes a math problem, it routes the equation here to get an exact, deterministic answer instead of hallucinating a number.

**Working Model:**
- Extremely lightweight parser (e.g., using `exp4j` or Mozilla Rhino).
- Parses string equations ("25 * (14 + 2)") and evaluates them.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User: 'What is 15% of 85?'] --> B[Engine 01 specifies 'MathTool']
    B --> C[Math Engine]
    C --> D[Parse Equation String]
    D --> E[Evaluate via exp4j]
    E --> F[Return Exact Float]
    F --> G[Engine 04 TTS]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM) or Engine 06 (Intent Router):** Equation strings.

**Outputs Sent To:**
- **Engine 01 (LLM):** Injects the answer back so the LLM can say "The answer is 12.75".

## 4. Implementation Logic & Code Structure
**Dependencies:** `net.objecthunter:exp4j:0.4.8`.

**Core Interfaces (Kotlin):**
```kotlin
class MathEngine {
    
    fun evaluate(equation: String): Double {
        return try {
            val expression = ExpressionBuilder(equation).build()
            expression.evaluate()
        } catch (e: Exception) {
            Double.NaN
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Invalid Syntax**
  - *Trigger:* The LLM passes a poorly formatted string ("25 x 4" instead of "25 * 4").
  - *Fallback:* The math engine catches the exception, sanitizes common errors (replacing 'x' with '*'), and retries. If it still fails, it returns `NaN`, prompting the LLM to apologize and fail gracefully.
