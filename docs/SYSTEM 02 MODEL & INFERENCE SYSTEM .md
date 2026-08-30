SYSTEM 02: MODEL & INFERENCE SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Inference System is a heavily isolated component. It acts as a black box to System 01: the Orchestrator passes a prompt and a required capability, and System 02 handles the hardware routing, dynamic memory allocation, execution, and cleanup.Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │                 REQUEST FROM SYSTEM 01                   │
                               │  [Capability Required] [Payload/Prompt] [Context Data]   │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │
                                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 02. MODEL & INFERENCE SYSTEM (Android Bound Service / Native JNI Bridge)                                                │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. INFERENCE ROUTER & RESOURCE MANAGER                                                                         │   │
│   │    - Evaluates required capability vs. current RAM availability.                                               │   │
│   │    - Selects optimal compute hardware (CPU / Adreno GPU / Hexagon NPU).                                        │   │
│   └───────────────────────────────────────────────┬────────────────────────────────────────────────────────────────┘   │
│                                                   │                                                                    │
│         ┌─────────────────────┬───────────────────┼───────────────────┬─────────────────────┐                          │
│         ▼                     ▼                   ▼                   ▼                     ▼                          │
│ ┌───────────────┐     ┌───────────────┐   ┌───────────────┐   ┌───────────────┐     ┌───────────────┐              │
│ │ STT ENGINE    │     │ FAST ROUTER   │   │ MAIN LLM      │   │ EMBEDDING     │     │ TTS ENGINE    │              │
│ │ (Speech-to-   │     │ (Intent/JSON) │   │ (Reasoning)   │   │ (Vector/RAG)  │     │ (Text-to-     │              │
│ │  Text)        │     │               │   │               │   │               │     │  Speech)      │              │
│ ├───────────────┤     ├───────────────┤   ├───────────────┤   ├───────────────┤     ├───────────────┤              │
│ │ whisper.cpp   │     │ ONNX Mobile   │   │ llama.cpp     │   │ ONNX Runtime  │     │ Piper TTS     │              │
│ │ JNI Bridge    │     │ or MediaPipe  │   │ JNI Bridge    │   │               │     │ Native JNI    │              │
│ │ (Tiny/Base)   │     │ (1B Model)    │   │ (3B/8B Model) │   │ (MiniLM-L6)   │     │               │              │
│ └───────┬───────┘     └───────┬───────┘   └───────┬───────┘   └───────┬───────┘     └───────┬───────┘              │
│         │                     │                   │                   │                     │                      │
│         ▼                     ▼                   ▼                   ▼                     ▼                      │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. LIFECYCLE & MEMORY CONTROLLER                                                                               │   │
│   │    - [LOAD]: Mmaps `.gguf` or `.onnx` files directly from Android local storage to RAM.                        │   │
│   │    - [EXECUTE]: Streams tokens back via Kotlin Coroutine Flows.                                                │   │
│   │    - [UNLOAD]: Calls native `free()` explicitly to release RAM back to Android OS immediately.                 │   │
│   └───────────────────────────────────────────────┬────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────────────────────┼────────────────────────────────────────────────────────────────────┘
                                                    │
                                                    │ Return Result / Stream Tokens
                                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │                  RESPONSE TO SYSTEM 01                   │
                               │   [JSON Intent] [Text Output] [Audio File] [Vectors]     │
                               └──────────────────────────────────────────────────────────┘
II. Model Allocation Matrix & Quantization StrategyRunning AI on Android requires aggressive quantization (compressing model weights from 16-bit floats down to 4-bit integers). You will store these models in the app's internal scoped storage (/data/user/0/com.eunice.core/files/models/).CapabilityRecommended ModelFormat / FrameworkExecution TargetRAM FootprintLifecycle PolicySTT (Voice)whisper-tiny.en.bin / whisper.cppCPU~100 MBKeep alive during active conversation; unload after 10s idle.Fast RouterLlama-3.2-1B-Instruct.gguf (Q4_K_M)GPU (Vulkan)~750 MBKeep alive persistently while screen is ON.Main LLMLlama-3.2-3B or Gemma-2-2B.gguf (Q4_K_M)GPU / NPU~1.8 GB - 2.2 GBLoad on demand only. Unload immediately after response generation.Embeddingsall-MiniLM-L6-v2.onnx / ONNX RTCPU~80 MBLoad strictly during RAG indexing or search queries.TTS (Speech)piper-en-us-lessac.onnx / PiperCPU~50 MBStreamed; unload after audio playback completes.III. Core Responsibilities & Mechanics1. The Java-to-Native Bridge (JNI)Because heavy matrix multiplication cannot be done efficiently in the Android JVM (Java/Kotlin), System 02 relies heavily on the Java Native Interface (JNI). You will write Kotlin interfaces that bind to C++ backend libraries. Just as a Java Fullstack application separates the frontend controller from the backend database, System 02 separates the Kotlin API surface from the C++ inference engine.2. Strict Memory Eviction (LMK Evasion)If your app consumes more than ~2.5GB of RAM in the background, the Android OS Low Memory Killer (LMK) will instantly crash EUNICE.Do not rely on the Java Garbage Collector (System.gc()).You must implement explicit unload() methods that trigger C++ memory release functions (e.g., llama_free_model() in llama.cpp).3. Asynchronous Token StreamingLLM generation takes time. To keep System 01 responsive, System 02 must yield results token-by-token using Kotlin Flow. This allows System 01 to start parsing the JSON or feeding the TTS engine before the LLM has even finished thinking.IV. Production Class Architecture (Kotlin + C++)1. The Capability ContractDefine the interfaces for what System 02 can do.Kotlinpackage com.eunice.inference

import kotlinx.coroutines.flow.Flow

sealed class InferenceRequest {
    data class TranscribeAudio(val audioFileUri: String) : InferenceRequest()
    data class GenerateText(val prompt: String, val requiresMainLLM: Boolean, val enforceJson: Boolean) : InferenceRequest()
    data class GenerateEmbeddings(val textChunk: String) : InferenceRequest()
    data class SynthesizeSpeech(val text: String) : InferenceRequest()
}

sealed class InferenceResult {
    data class TextStream(val tokenFlow: Flow<String>) : InferenceResult()
    data class TextComplete(val fullText: String) : InferenceResult()
    data class VectorSpace(val embeddings: FloatArray) : InferenceResult()
    data class AudioFile(val filePath: String) : InferenceResult()
    data class Error(val reason: String) : InferenceResult()
}
2. The Llama.cpp JNI Wrapper (The Core Engine)This is the Singleton manager responsible for interfacing with the native C++ library.Kotlinpackage com.eunice.inference.llm

import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class LlamaCppManager private constructor() {

    init {
        // Load the compiled C++ library (.so file) built via Android NDK
        System.loadLibrary("llama-android")
    }

    private var modelPointer: Long = 0 // Tracks the C++ memory address of the loaded model

    // 1. LOAD MODEL
    suspend fun loadModel(modelPath: String, useGpu: Boolean = true) = withContext(Dispatchers.IO) {
        if (modelPointer != 0L) return@withContext // Already loaded
        
        Log.i("EUNICE_SYS02", "Allocating RAM for model: $modelPath")
        val params = nativeGetDefaultParams()
        if (useGpu) {
            params.n_gpu_layers = 99 // Offload all layers to Adreno GPU via Vulkan
        }
        
        modelPointer = nativeLoadModel(modelPath, params)
        if (modelPointer == 0L) throw OutOfMemoryError("Failed to load model into RAM.")
    }

    // 2. EXECUTE INFERENCE (Stream Tokens)
    fun generate(prompt: String, jsonGrammar: Boolean = false): Flow<String> = kotlinx.coroutines.flow.flow {
        require(modelPointer != 0L) { "Model not loaded in RAM" }
        
        nativeStartInference(modelPointer, prompt, jsonGrammar)
        
        var isFinished = false
        while (!isFinished) {
            val token = nativeGetNextToken(modelPointer)
            if (token == "<|end_of_text|>") {
                isFinished = true
            } else {
                emit(token)
            }
        }
    }

    // 3. UNLOAD MODEL (Critical for Mobile)
    suspend fun unloadModel() = withContext(Dispatchers.IO) {
        if (modelPointer != 0L) {
            Log.i("EUNICE_SYS02", "Releasing model RAM to OS.")
            nativeFreeModel(modelPointer)
            modelPointer = 0L
        }
    }

    // --- JNI C++ Bindings ---
    private external fun nativeGetDefaultParams(): LlamaParams
    private external fun nativeLoadModel(path: String, params: LlamaParams): Long
    private external fun nativeStartInference(modelPtr: Long, prompt: String, enforceJson: Boolean)
    private external fun nativeGetNextToken(modelPtr: Long): String
    private external fun nativeFreeModel(modelPtr: Long)

    companion object {
        val instance by lazy { LlamaCppManager() }
    }
}
3. The Router & Resource ManagerThis layer decides which model to load based on the request from System 01.Kotlinclass InferenceRouter {
    
    private val fastModelPath = "/data/user/0/com.eunice.core/files/models/llama-3.2-1b.gguf"
    private val mainModelPath = "/data/user/0/com.eunice.core/files/models/gemma-2b.gguf"

    suspend fun processTextRequest(request: InferenceRequest.GenerateText): InferenceResult {
        val engine = LlamaCppManager.instance
        val targetModel = if (request.requiresMainLLM) mainModelPath else fastModelPath

        return try {
            // 1. Ensure correct model is in memory
            engine.loadModel(targetModel)
            
            // 2. Generate
            val tokenFlow = engine.generate(request.prompt, request.enforceJson)
            
            // 3. Return the Flow to System 01
            InferenceResult.TextStream(tokenFlow)
        } catch (e: Exception) {
            InferenceResult.Error(e.message ?: "Inference Failed")
        } finally {
            // 4. Strict Resource Management Rule:
            // If we used the massive Main LLM, we MUST unload it immediately to save RAM.
            if (request.requiresMainLLM) {
                engine.unloadModel() 
            }
        }
    }
}
V. Implementation Roadmap & R&D PathPhase 1: The Native Build Environment (Week 1)Goal: Successfully compile C++ AI libraries for Android ARM64.Tasks:Set up Android NDK (Native Development Kit) and CMake in your build environment.Clone the llama.cpp repository. Study their examples/llama.android project.Compile the .so (Shared Object) libraries for llama.cpp targeting arm64-v8a with Vulkan GPU support enabled.Phase 2: Core Model Integration (Week 2)Goal: Get basic text generation and memory management working.Tasks:Implement the LlamaCppManager Kotlin wrapper.Download quantized .gguf models (Q4_K_M) via HuggingFace and push them to your Android device via adb push.Write unit tests strictly monitoring RAM usage during loadModel() and unloadModel().Phase 3: The Audio Modalities (Week 3)Goal: Enable Ears (STT) and Mouth (TTS).Tasks:Integrate whisper.cpp Android bindings for local Speech-to-Text.Integrate ONNX Runtime Mobile via Gradle dependencies. Load the Piper TTS .onnx model.Implement audio recording via AudioRecord API and route the byte buffer directly to Whisper.Phase 4: Vector Generation & Router Hardening (Week 4)Goal: Finalize embeddings for System 08 (Memory) and stabilize the router.Tasks:Load the MiniLM-L6 model using MediaPipe or ONNX Runtime to generate 384-dimensional float arrays (embeddings) from text.Finalize the InferenceRouter to ensure multiple models don't load simultaneously and cause an Out-Of-Memory (OOM) crash.VI. Critical Android Hardware ConstraintsWhen building this, keep these physical limitations in mind:Thermal Throttling: Running LLM inference on a phone generates massive heat. If the CPU temperature exceeds ~45°C, Android will severely throttle the clock speed. System 02 must execute tasks as quickly as possible and return to idle.Context Window Limitations: Do not pass the entire conversation history to the model. Maximize the context window at 2048 tokens for mobile. Depend heavily on System 08 (RAG) to inject only the most relevant 2-3 memory chunks into the prompt.App Standby Buckets: Android restricts background CPU usage. Because System 02 runs inside the Foreground Service created in System 01, you bypass these restrictions. However, excessive background battery drain will trigger OS warnings to the user.