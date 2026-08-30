# ENGINE 22: RAG ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Retrieval-Augmented Generation (RAG) Engine powers EUNICE's ability to answer questions based on your local data. Instead of relying solely on the LLM's pre-trained knowledge, the RAG engine intercepts a user's question, searches local databases for the answer, and hands the facts to the LLM to format into a conversational response.

**Working Model:**
- Sits exactly between the User Query and the LLM execution.
- Coordinates between Engine 20 (Vector DB) and Engine 01 (LLM).

## 2. System Design & Architecture
```mermaid
graph TD
    A[User Question: 'What is John's address?'] --> B{RAG Engine}
    B --> C[Call Engine 21 to generate Vector]
    C --> D[Query Engine 20 Vector Index]
    D --> E[Retrieve Top 3 matching paragraphs]
    E --> F[Inject into LLM Prompt]
    F --> G[Engine 01 outputs accurate answer]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 01:** Triggers RAG mode when it detects a question it cannot answer from short-term memory.

**Outputs Sent To:**
- **Engine 01:** A highly formatted prompt template containing the injected context.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class RagEngine(
    private val vectorDb: VectorDatabaseEngine,
    private val embedder: EmbeddingEngine
) {
    fun executeRetrieval(userQuery: String): String {
        val queryVector = embedder.embed(userQuery)
        val contextChunks = vectorDb.search(queryVector, topK = 3)
        
        return """
            Answer the user's question based ONLY on the following context:
            ---
            ${contextChunks.joinToString("\n")}
            ---
            Question: $userQuery
        """.trimIndent()
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: No Context Found**
  - *Trigger:* The Vector DB returns chunks with a Cosine Similarity score below 0.4 (meaning they are irrelevant).
  - *Fallback:* The RAG Engine intercepts the low-score result and prevents injecting garbage into the LLM prompt. Instead, it instructs the LLM: "Local memory has no information on this topic."
