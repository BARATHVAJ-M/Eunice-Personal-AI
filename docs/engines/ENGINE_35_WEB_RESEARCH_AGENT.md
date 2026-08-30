# ENGINE 35: WEB RESEARCH AGENT (Implementation Blueprint)

## 1. Core Purpose & Working Model
Unlike the simple Browser Engine (34) which just fetches a single URL, the Web Research Agent is a complex, multi-step autonomous loop (Agentic workflow). When asked a complex question (e.g., "Compare the latest battery tech in Samsung vs Apple"), it searches Google, reads multiple pages, synthesizes the data, and checks its own work before presenting a final answer.

**Working Model:**
- Operates primarily using Tier 3 (Main LLM).
- Uses the `ReAct` (Reasoning and Acting) loop to dynamically decide what to search for.
- Capable of running for several minutes in the background.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User Query] --> B[Initialize Research Agent]
    B --> C{LLM Thought Loop}
    C -->|Generate Search Query| D[SearchTool API]
    D --> E[Return Search Results]
    E --> C
    C -->|Select URL| F[Browser Engine 34]
    F --> G[Extract Page Text]
    G --> C
    C -->|Enough Info Gathered| H[Synthesize Final Report]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 01 (Orchestrator):** Triggers the agent with the complex query.

**Outputs Sent To:**
- **System 13 (UI):** Streams incremental updates (e.g., *"Searching web..."*, *"Reading article..."*) to keep the user engaged.
- **Engine 04 (TTS):** Speaks the summarized final report.

## 4. Implementation Logic & Code Structure
**Dependencies:** `Tavily` Search API or SerpAPI (for Google results).

**Core Interfaces (Kotlin):**
```kotlin
class WebResearchAgent(private val llm: LlmEngine, private val browser: BrowserEngine) {
    
    suspend fun research(topic: String): String {
        var context = ""
        var attempts = 0
        
        while (attempts < 5) {
            val llmAction = llm.generateSearchPlan(topic, context)
            if (llmAction.isFinished) return llmAction.finalAnswer
            
            val searchResults = executeSearchApi(llmAction.searchQuery)
            val articleText = browser.fetchArticleText(searchResults.topUrl)
            
            context += "\nData from ${searchResults.topUrl}: $articleText"
            attempts++
        }
        return "I could not find a conclusive answer after 5 searches."
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Infinite Loop / Hallucination**
  - *Trigger:* The LLM keeps generating the exact same search query and reading the exact same useless URL.
  - *Fallback:* The Agent framework enforces a strict `max_steps` counter (e.g., 5). If the loop isn't broken, the agent forcibly halts and returns whatever partial data it collected.
