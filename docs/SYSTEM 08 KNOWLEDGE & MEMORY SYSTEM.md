SYSTEM 08: KNOWLEDGE & MEMORY SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Knowledge & Memory System is EUNICE’s internal brain. It implements a local Retrieval-Augmented Generation (RAG) architecture heavily inspired by the mem0-agent and graphiti-agent repositories you researched.Unlike a standard database that just saves what it is told, System 08 utilizes an LLM-driven Memory Evaluator to actively decide if a piece of information is temporary context, long-term personal knowledge, or disposable noise.Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │               DATA STREAM FROM SYSTEM 01                 │
                               │  [Conversation Logs] [Extracted Web Text] [Local Files]  │
                               └────────────┬─────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 08. KNOWLEDGE & MEMORY SYSTEM                                                                                          │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. MEMORY EVALUATOR (The "Mem0" Router)                                                                        │   │
│   │    - System 02 (Small LLM) evaluates the input string:                                                         │   │
│   │    - System 02 (Small LLM) evaluates the input string to determine the Lifecycle Priority.                     │   │
│   │    - Output: [PRIORITY_0_IGNORE], [PRIORITY_1_TEMP], [PRIORITY_2_PERM], [PRIORITY_3_ASK]                       │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │ (If SAVE)                                                                          │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. LOCAL EMBEDDING ENGINE                                                                                      │   │
│   │    - ONNX Runtime Mobile processes text chunks through `all-MiniLM-L6-v2`.                                     │   │
│   │    - Outputs a 384-dimensional mathematical FloatArray (Vector Embedding).                                     │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. ON-DEVICE VECTOR DATABASE (Storage & HNSW Indexing)                                                         │   │
│   │                                                                                                                │   │
│   │ ┌─────────────────────────────────────────┐      ┌───────────────────────────────────────────────────────────┐ │   │
│   │ │ VECTOR EMBEDDING STORE (ObjectBox /     │ ◄──► │ RELATIONAL METADATA STORE (Provenance)                    │ │   │
│   │ │ sqlite-vec)                             │      │ - Tracks Source ID, Timestamp, Expiration, Entity Tags.   │ │   │
│   │ │ - Executes Approximate Nearest Neighbor │      │ - E.g., Source: "WhatsApp_John", Date: "2026-08-12"       │ │   │
│   │ │   (ANN) Search via Cosine Similarity.   │      │                                                           │ │   │
│   │ └─────────────────────────────────────────┘      └───────────────────────────────────────────────────────────┘ │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Vector Search Triggered by User Prompt
                                    ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 4. KNOWLEDGE RETRIEVAL & RAG INJECTION                                                                                 │
│    - When the user asks a question, the query is embedded, and the closest matching chunks are retrieved.              │
│    - The extracted knowledge is concatenated into System 01's system prompt prior to LLM execution.                    │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
II. Android System Hooks & API MatrixRunning vector search on a mobile device requires specialized embedded databases rather than cloud solutions like Pinecone or Weaviate.Sub-SystemTechnology / FrameworkFootprintExecution StrategyVector DatabaseObjectBox 4.0+ (or sqlite-vec)~8 MBEmploys HNSW (Hierarchical Navigable Small World) algorithms for lightning-fast on-device similarity search.Embedding Modelall-MiniLM-L6-v2~80 MBRuns via ONNX Runtime Mobile. Generates 384-dimensional vectors. Extremely fast on Android CPUs.Memory ExtractionLlama-3.2-1B (via System 02)SharedA lightweight local LLM extracts relationships (e.g., "User -> likes -> spicy food") from raw text using JSON schema constraints.Data EncryptionSQLCipher / ObjectBox EncryptedNativeEncrypts the vector indices and metadata at rest, securing deeply personal RAG knowledge from device compromise.III. Core Responsibilities & Mechanics1. Vector Search MathematicsWhen System 08 searches for memory, it calculates the mathematical distance between the user's prompt vector and the stored memory vectors using Cosine Similarity:$$\text{similarity}(A, B) = \frac{A \cdot B}{\Vert{}A\Vert{} \Vert{}B\Vert{}}$$A score closer to $1.0$ indicates perfect semantic overlap, even if the exact keywords differ (e.g., matching "I have a dog" with "User owns a canine").2. The Memory Evaluator (4-Tier Priority Lifecycle)
To prevent the vector database from filling up with useless chatter (e.g., "Good morning EUNICE") while safely tracking user habits, System 08 uses a strict 4-Tier Lifecycle evaluation prompt:

*   **PRIORITY 0 (Ephemeral/Noise):** Basic chatter, math calculations, light toggles.
    *   *Action:* Never saved. Discarded immediately from RAM.
*   **PRIORITY 1 (Short-Term Context):** Current tasks, daily agendas, temporary state (e.g., "I'm working on the Android app right now").
    *   *Action:* Extracted and saved with a strict 24-hour Time-To-Live (TTL).
*   **PRIORITY 2 (Core Identity - Permanent):** Favorites, relationships, home address, explicit rules (e.g., "I like dark mode").
    *   *Action:* Extracted and saved permanently (TTL = 0) to local encrypted vector storage.
*   **PRIORITY 3 (Ambiguous / HITL Ask-to-Save):** Information that seems highly relevant but EUNICE is unsure if the user wants it tracked (e.g., "I'm thinking of buying a new car").
    *   *Action:* Triggers the **Ask-to-Save Loop**. EUNICE pauses and uses Voice/UI to ask: *"Sir, this seems important. Should I save this to your permanent memory?"*

System Prompt Example for Mem0 Evaluator:
Plaintext
System Prompt: You are a memory extractor. Analyze the user's input and categorize it into PRIORITY 0, 1, 2, or 3.
If it is a permanent fact or preference, extract it as JSON and assign PRIORITY 2.
Input: "Remind me next time that my brother John is allergic to peanuts."
Output: {"priority": 2, "entity": "John", "relation": "brother", "fact": "allergic to peanuts", "ttl_ms": 0}

This structured JSON is what actually gets embedded and saved, allowing EUNICE to continuously adapt to the user's behavior.3. Expiration & Garbage CollectionKnowledge has a shelf life. "My parking spot is 4B" is useless tomorrow. System 08 attaches a Time-To-Live (TTL) integer to temporary memories. A scheduled Android WorkManager job runs every night while the phone charges to execute a DELETE query on expired vectors, keeping the database highly optimized.IV. Production Class Architecture (Kotlin)1. Vector Database Schema (ObjectBox Example)ObjectBox natively supports HNSW vector indexing in Kotlin without requiring complex C++ JNI setups like FAISS.Kotlinpackage com.eunice.memory.data

import io.objectbox.annotation.Entity
import io.objectbox.annotation.Id
import io.objectbox.annotation.HnswIndex

@Entity
data class MemoryChunk(
    @Id var id: Long = 0,
    
    // The actual text context (e.g., "User's brother is John")
    var content: String,
    
    // Provenance (Where did this come from?)
    var sourceUri: String? = null,
    
    var creationTimestampMs: Long = System.currentTimeMillis(),
    
    // TTL for auto-deletion (0 = permanent)
    var expirationTimestampMs: Long = 0L,
    
    // The 384-dimensional Vector for Cosine Similarity search
    @HnswIndex(dimensions = 384)
    var embedding: FloatArray? = null
)
2. The Local Embedding Engine (EmbeddingEngine.kt)Converts strings into arrays of floats using the ONNX model.Kotlinpackage com.eunice.memory.engine

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer

class EmbeddingEngine(modelPath: String) {

    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession

    init {
        val options = OrtSession.SessionOptions().apply {
            // Optimize for mobile CPU
            setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        }
        session = env.createSession(modelPath, options)
    }

    fun generateEmbedding(text: String): FloatArray {
        // Note: You must implement a tokenizer here to convert the String 
        // into token IDs (IntArray) before passing to the ONNX tensor.
        val tokenIds = tokenizeText(text) 
        
        val inputTensor = OnnxTensor.createTensor(env, arrayOf(tokenIds))
        val inputs = mapOf("input_ids" to inputTensor)

        val results = session.run(inputs)
        val embeddingOutput = results[0].value as Array<FloatArray>
        
        inputTensor.close()
        results.close()
        
        return embeddingOutput[0] // Returns the 384-dimensional float array
    }

    private fun tokenizeText(text: String): LongArray {
        // HuggingFace Tokenizer implementation (e.g. WordPiece)
        return longArrayOf() 
    }
}
3. Knowledge Retrieval & RAG Pipeline (KnowledgeRetriever.kt)Kotlinpackage com.eunice.memory.engine

import com.eunice.memory.data.MemoryChunk
import com.eunice.memory.data.MemoryChunk_
import io.objectbox.Box
import io.objectbox.BoxStore

class KnowledgeRetriever(
    private val boxStore: BoxStore,
    private val embeddingEngine: EmbeddingEngine
) {
    private val memoryBox: Box<MemoryChunk> = boxStore.boxFor(MemoryChunk::class.java)

    fun retrieveContext(userQuery: String, maxResults: Int = 3): List<String> {
        // 1. Convert the user's question into a mathematical vector
        val queryVector = embeddingEngine.generateEmbedding(userQuery)

        // 2. Perform Approximate Nearest Neighbor (ANN) search on the database
        val query = memoryBox.query()
            .nearestNeighbors(MemoryChunk_.embedding, queryVector, maxResults)
            .build()

        val results = query.find()
        query.close()

        // 3. Filter out expired memories
        val currentTime = System.currentTimeMillis()
        val validMemories = results.filter { 
            it.expirationTimestampMs == 0L || it.expirationTimestampMs > currentTime 
        }

        // 4. Return the raw text for System 01 to inject into the LLM prompt
        return validMemories.map { it.content }
    }
}
V. Step-by-Step Implementation Roadmap┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: VECTOR DATABASE CONFIGURATION (Week 1)                                                │
│ - Integrate ObjectBox 4.0+ (or compile `sqlite-vec` via NDK).                                  │
│ - Define the `MemoryChunk` entity schema and test standard CRUD operations.                    │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: LOCAL EMBEDDING PIPELINE (Week 2)                                                     │
│ - Implement ONNX Runtime Mobile dependencies.                                                  │
│ - Build a local WordPiece tokenizer in Kotlin to process strings.                              │
│ - Load the quantized `all-MiniLM-L6-v2` ONNX model and validate 384-dimension outputs.         │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: THE MEM0 EVALUATOR (Week 3)                                                           │
│ - Build the JSON-schema prompt for System 02 to evaluate incoming text streams.                │
│ - Map the LLM's JSON output directly into `MemoryChunk` database insertions.                   │
│ - Implement the TTL (Time-To-Live) garbage collection logic.                                   │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: RAG INJECTION & CONTEXT WINDOWING (Week 4)                                            │
│ - Hook the `KnowledgeRetriever` into System 01's pre-execution routing.                        │
│ - Format retrieved chunks perfectly into the LLM context window to prevent hallucinations.     │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
VI. Failure Recovery, Edge Cases & Constraints1. The "Lost in the Middle" PhenomenonProblem: If you retrieve 15 memory chunks and feed them all to the LLM, small local models (like Gemma-2-2B) will often ignore the knowledge placed in the middle of the prompt.Solution: Strictly limit maxResults to 3 or 4 chunks. Use a reranker if necessary, but keep the context injected into the final LLM prompt as concise as possible.2. RAM Overlap (Embedding Model vs. Main LLM)Problem: If the MiniLM model (80MB) and the Main Reasoning LLM (1.8GB) are loaded into RAM simultaneously during a RAG query, the Android OS might terminate the app.Solution: Execute sequentially.Load ONNX model $\rightarrow$ generate query vector $\rightarrow$ unload ONNX model.Query DB $\rightarrow$ get text results.Load Main LLM $\rightarrow$ generate text response $\rightarrow$ unload Main LLM.3. Tokenizer IncompatibilitiesProblem: The Python sentence-transformers library handles tokenization invisibly. On Android, you must write or import a raw Kotlin tokenizer that perfectly matches the vocabulary file (vocab.txt) of the MiniLM model, or the resulting vectors will be garbage.Solution: Port the HuggingFace tokenizers library using JNI, or use the pre-built tokenization utilities within the MediaPipe Tasks Text API which handles MiniLM out-of-the-box.