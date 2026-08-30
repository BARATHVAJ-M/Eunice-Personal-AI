# ENGINE 65: MEDIA GENERATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Since deep video/photo vision was removed for optimization, the Media Generation Engine is restricted solely to lightweight, API-driven image generation if the user explicitly asks for it (e.g., "Draw me a picture of a cat").

**Working Model:**
- Purely cloud-dependent (Tier 2/3). Because a local diffusion model (1-4GB) would exceed the 2.5GB RAM LMK limit alongside the main LLM, this engine strictly requires network access.
- Uses Stable Diffusion APIs or DALL-E APIs. No local generation is permitted to protect the RAM budget.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 specifies 'ImageGenerationTool'] --> B[Media Generation Engine]
    B --> C[HTTP POST to Stability AI / OpenAI]
    C --> D[Download Image Bytes]
    D --> E[Save to /Pictures/Eunice]
    E --> F[Trigger System 13 UI Renderer]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** The refined prompt to draw.

**Outputs Sent To:**
- **Engine 54 (UI Render):** A URI pointing to the saved image to display on screen.

## 4. Implementation Logic & Code Structure
**Dependencies:** OkHttp.

**Core Interfaces (Kotlin):**
```kotlin
class MediaGenerationEngine(private val context: Context) {
    
    suspend fun generateImage(prompt: String): Uri? {
        // Assume HTTP execution to external API returns byte array
        val imageBytes = executeCloudGenerationApi(prompt) ?: return null
        
        // Save using MediaStore for modern Android 10+
        val contentValues = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "eunice_gen_${System.currentTimeMillis()}.png")
            put(MediaStore.MediaColumns.MIME_TYPE, "image/png")
            put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Eunice")
        }
        
        val uri = context.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, contentValues)
        uri?.let {
            context.contentResolver.openOutputStream(it)?.use { out -> out.write(imageBytes) }
        }
        return uri
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Offline**
  - *Trigger:* User asks to draw a picture while on an airplane.
  - *Fallback:* Fails instantly without trying. EUNICE responds: "I cannot generate images while offline."
