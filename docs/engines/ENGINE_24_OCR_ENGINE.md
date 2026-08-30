# ENGINE 24: OCR ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The OCR (Optical Character Recognition) Engine allows EUNICE to "read" images. If a user receives a screenshot or a photo of a receipt, this engine extracts the visible text so the LLM or Document Engine can process it.

**Working Model:**
- Executed on-demand when an image is selected or received.
- Runs completely locally using Google's ML Kit (on-device variant) or Tesseract.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Image URI or Bitmap] --> B[OCR Engine]
    B --> C[ML Kit TextRecognition API]
    C -->|Analyze VisionImage| D[Extract Text Blocks]
    D --> E[Combine Blocks with layout preservation]
    E --> F[Output String]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 06 (Personal Data) / Gallery Tool:** Passes a `Bitmap` or `Uri`.

**Outputs Sent To:**
- **Engine 23 (Document Engine) or Engine 01 (LLM):** The raw text extracted from the image.

## 4. Implementation Logic & Code Structure
**Dependencies:** `com.google.mlkit:text-recognition` (Local model, ~20MB).

**Core Interfaces (Kotlin):**
```kotlin
class OcrEngine(private val context: Context) {
    private val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)

    suspend fun extractText(uri: Uri): String = suspendCoroutine { cont ->
        try {
            val image = InputImage.fromFilePath(context, uri)
            recognizer.process(image)
                .addOnSuccessListener { visionText ->
                    cont.resume(visionText.text) // Combines blocks into a single string
                }
                .addOnFailureListener { e ->
                    Log.e("EUNICE", "OCR Failed", e)
                    cont.resume("")
                }
        } catch (e: IOException) {
            cont.resume("")
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Illegible Image**
  - *Trigger:* A blurry photo returns garbage text (e.g., "H3ll0 \/\/orld").
  - *Fallback:* If the OCR outputs text with a high ratio of non-alphanumeric characters, the engine flags the output as `LOW_CONFIDENCE`. The LLM is instructed: "The following text was extracted from an image but is low quality. Do not treat it as absolute fact."
