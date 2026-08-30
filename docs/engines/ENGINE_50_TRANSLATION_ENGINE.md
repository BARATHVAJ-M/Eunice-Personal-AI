# ENGINE 50: TRANSLATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Translation Engine provides fast, offline translation between languages. While the main LLM can translate text, utilizing dedicated translation models is often much faster and consumes less RAM.

**Working Model:**
- Uses Google ML Kit's On-Device Translation models.
- Operates on demand when explicit translation intents are detected.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Intent: 'Translate X to Spanish'] --> B[Translation Engine]
    B --> C{Check ML Kit Models}
    C -->|Model Missing| D[Trigger Background Download]
    C -->|Model Present| E[Execute Translation]
    E --> F[Return Translated String to TTS/UI]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 06 (Intent Router):** Fast path for direct translation commands.
- **Engine 01 (LLM):** If the LLM delegates a heavy translation block.

**Outputs Sent To:**
- **Engine 04 (TTS):** Speaks the translated text.

## 4. Implementation Logic & Code Structure
**Dependencies:** `com.google.mlkit:translate`.

**Core Interfaces (Kotlin):**
```kotlin
class TranslationEngine(private val context: Context) {
    
    suspend fun translate(text: String, targetLang: String): String = suspendCoroutine { cont ->
        val languageIdentifier = LanguageIdentification.getClient()
        languageIdentifier.identifyLanguage(text)
            .addOnSuccessListener { languageCode ->
                val sourceLang = if (languageCode != "und") languageCode else TranslateLanguage.ENGLISH
                
                val options = TranslatorOptions.Builder()
                    .setSourceLanguage(sourceLang)
                    .setTargetLanguage(targetLang) // e.g., TranslateLanguage.TAMIL
                    .build()
                    
                val translator = Translation.getClient(options)
                translator.downloadModelIfNeeded()
                    .addOnSuccessListener {
                        translator.translate(text)
                            .addOnSuccessListener { result -> cont.resume(result) }
                            .addOnFailureListener { e -> cont.resume("Translation failed: ${e.message}") }
                    }
                    .addOnFailureListener { e ->
                        cont.resume("Model download failed: ${e.message}")
                    }
            }
            .addOnFailureListener {
                cont.resume("Translation failed: language not identified")
            }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Model Download Required**
  - *Trigger:* The user asks for translation to Japanese, but the 30MB model isn't on the phone.
  - *Fallback:* The engine detects the missing model. It replies: "I need to download the Japanese language pack. One moment." Once the download finishes, it executes the translation automatically.
