# ENGINE 56: CLOUD FALLBACK ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
While EUNICE is built to be 100% offline, there are times when the local 4B model isn't smart enough (e.g., writing complex code, deep logical analysis) or the phone battery is too low. The Cloud Fallback Engine routes the query to an external API (like Groq, OpenAI, or a personal home server) securely.

**Working Model:**
- Only triggered if explicitly requested by the user, or if Engine 43 (Battery) disables local inference.
- Manages API keys securely.

## 2. System Design & Architecture
```mermaid
graph LR
    A[System 01 Routing] --> B{Battery Dead?}
    B -->|Yes| C[Cloud Fallback Engine]
    C --> D[HTTP POST to Groq API / Llama 3 70B]
    D --> E[Stream response back to Engine 04]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 01 (Orchestrator).**

**Outputs Sent To:**
- **External Web APIs.**

## 4. Implementation Logic & Code Structure
**Dependencies:** Retrofit.

**Core Interfaces (Kotlin):**
```kotlin
class CloudFallbackEngine {
    
    suspend fun generateWithCloud(prompt: String, contextStr: String): Flow<String> = flow {
        val apiKey = getDecryptedApiKey()
        val requestBody = """
            {
                "model": "llama3-70b-8192",
                "messages": [
                    {"role": "system", "content": "$contextStr"},
                    {"role": "user", "content": "$prompt"}
                ],
                "stream": true
            }
        """.trimIndent()
        
        // Execute HTTP POST
        val response = httpClient.post("https://api.groq.com/openai/v1/chat/completions", requestBody, apiKey)
        response.body?.source()?.let { source ->
            while (!source.exhausted()) {
                val line = source.readUtf8Line()
                if (line?.startsWith("data: ") == true && line != "data: [DONE]") {
                    val json = JSONObject(line.substring(6))
                    val token = json.getJSONArray("choices").getJSONObject(0)
                                    .getJSONObject("delta").optString("content", "")
                    emit(token)
                }
            }
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: No Internet**
  - *Trigger:* Battery is dead (forcing cloud), but Airplane mode is on.
  - *Fallback:* Total failure of Tier 2 and Tier 3. EUNICE reverts to Tier 1 (System 16 Zero-LLM). If the user asks a complex question, EUNICE will respond via hardcoded rule: "I am in extreme power-saving mode and offline. I cannot answer that right now."
