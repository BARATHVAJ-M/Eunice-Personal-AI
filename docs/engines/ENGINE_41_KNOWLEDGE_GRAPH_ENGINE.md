# ENGINE 41: KNOWLEDGE GRAPH ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
While the Vector Database (Engine 20) is great for fuzzy matching paragraphs, the Knowledge Graph Engine maps explicit relationships. If the LLM extracts "John is Sarah's brother", this engine stores that explicit Node-Edge-Node relationship.

**Working Model:**
- Operates on a lightweight local graph database structure (built on top of SQLite).
- Helps EUNICE answer multi-hop logical questions instantly.

## 2. System Design & Architecture
```mermaid
graph LR
    A[LLM Extracts Fact] --> B[Knowledge Graph Engine]
    B -->|Node: John| C[(Graph SQLite DB)]
    B -->|Edge: Brother of| C
    B -->|Node: Sarah| C
    
    D[Query: 'Who is Sarah's brother?'] --> E[Graph Traversal]
    E --> F[Return 'John']
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 18 (Memory Policy):** When a fact is marked as PRIORITY 2 (Permanent) and has clear relationship metadata.

**Outputs Sent To:**
- **Engine 17 (Memory System):** Injected into the context window alongside vector results.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
@Entity(tableName = "graph_edges")
data class GraphEdge(
    @PrimaryKey(autoGenerate = true) val id: Int = 0,
    val subjectNode: String, // "John"
    val relation: String,    // "IS_BROTHER_OF"
    val objectNode: String   // "Sarah"
)

class KnowledgeGraphEngine(private val db: GraphDao) {
    fun queryRelation(subject: String, relation: String): List<String> {
        return db.getObjectsForSubject(subject, relation)
    }
    
    fun insertFact(subject: String, relation: String, obj: String) {
        db.insertEdge(GraphEdge(subjectNode = subject, relation = relation, objectNode = obj))
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Contradicting Facts**
  - *Trigger:* User later says "Actually, John is Sarah's cousin."
  - *Fallback:* The LLM detects the contradiction and calls an explicit `UpdateGraphEdge` tool to overwrite the relation, deleting the "IS_BROTHER_OF" edge.
