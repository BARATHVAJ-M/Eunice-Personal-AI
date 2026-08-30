# ENGINE 20: VECTOR DATABASE / VECTOR INDEX (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Vector Database stores unstructured knowledge (conversations, document paragraphs, notes) as mathematical arrays. It allows EUNICE to perform semantic search—finding concepts that "mean" the same thing even if the exact keywords differ.

**Working Model:**
- Uses an embedded Android-compatible vector store (e.g., ObjectBox with HNSW indexing, or `sqlite-vec` via NDK).
- Executes Approximate Nearest Neighbor (ANN) cosine similarity search locally.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 21 Embedding FloatArray] --> B[ObjectBox HNSW Index]
    B --> C[(Vector Storage)]
    
    D[Query FloatArray] --> B
    B --> E[Calculate Cosine Similarity]
    E --> F[Return Top K Results]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 21 (Embedding Engine):** The 384-dimensional float arrays representing the text.

**Outputs Sent To:**
- **Engine 17 (Memory System):** The matching raw text strings associated with the nearest vectors.

## 4. Implementation Logic & Code Structure
**Dependencies:** ObjectBox 4.0+.

**Core Interfaces (Kotlin):**
```kotlin
@Entity
data class VectorChunk(
    @Id var id: Long = 0,
    var textContent: String,
    @HnswIndex(dimensions = 384) var embedding: FloatArray? = null
)

class VectorDatabaseEngine(private val boxStore: BoxStore) {
    fun search(queryVector: FloatArray, topK: Int = 3): List<String> {
        val query = boxStore.boxFor(VectorChunk::class.java).query()
            .nearestNeighbors(VectorChunk_.embedding, queryVector, topK)
            .build()
        return query.find().map { it.textContent }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Index Rebuild Failure**
  - *Trigger:* HNSW index gets fragmented after thousands of inserts/deletes.
  - *Fallback:* A background WorkManager task periodically optimizes or rebuilds the index while the phone is charging and idle.
