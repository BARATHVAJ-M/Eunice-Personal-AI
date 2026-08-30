# ENGINE 21: EMBEDDING MODEL (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Embedding Model converts text strings into multi-dimensional mathematical vectors (FloatArrays). This is a strict prerequisite for Engine 20 (Vector Database). 

**Working Model:**
- Runs a tiny, highly-quantized transformer model (e.g., `all-MiniLM-L6-v2`, ~80MB) directly on the device using ONNX Runtime Mobile.
- Extremely fast execution on standard Android CPUs.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Raw Text String] --> B[Kotlin WordPiece Tokenizer]
    B -->|Token IDs| C[ONNX Runtime Session]
    C --> D[MiniLM-L6-v2 Model]
    D -->|Inference| E[384-Dim FloatArray Output]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 17/18:** Raw strings that need to be saved or queried.

**Outputs Sent To:**
- **Engine 20 (Vector DB):** The mathematical vector array.

## 4. Implementation Logic & Code Structure
**Dependencies:** `onnxruntime-android`.

**Core Interfaces (Kotlin):**
```kotlin
class EmbeddingEngine(private val modelPath: String) {
    private val env = OrtEnvironment.getEnvironment()
    private val session = env.createSession(modelPath, OrtSession.SessionOptions())

    fun embed(text: String): FloatArray {
        val tokens = tokenize(text)
        val tensor = OnnxTensor.createTensor(env, arrayOf(tokens))
        val result = session.run(mapOf("input_ids" to tensor))
        return (result[0].value as Array<FloatArray>)[0]
    }
    
    private val tokenizer by lazy {
        ai.djl.huggingface.tokenizers.HuggingFaceTokenizer.newInstance(
            Paths.get(modelPath.replace("model.onnx", "tokenizer.json"))
        )
    }

    private fun tokenize(text: String): LongArray {
        val encoding = tokenizer.encode(text)
        return encoding.ids
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: RAM Collision**
  - *Trigger:* Loading the 80MB ONNX model while the 2GB Main LLM is also loaded causes an OOM crash.
  - *Fallback:* The Orchestrator must enforce **Sequential Execution**. Unload the Main LLM -> Load ONNX -> Generate Vector -> Unload ONNX -> Reload Main LLM. Never keep both in RAM simultaneously on devices with < 8GB RAM.
