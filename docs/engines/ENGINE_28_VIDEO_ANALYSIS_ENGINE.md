# ENGINE 28: VIDEO ANALYSIS ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Since deep frame-by-frame visual tracking was removed to optimize battery (Engines 25-27), the Video Analysis Engine is a lightweight alternative. It extracts metadata, audio transcripts, and keyframes from videos without running continuous heavy computer vision models.

**Working Model:**
- Runs on-demand.
- Separates audio from video, pushing audio to Engine 03 (STT) for transcription.
- Pulls only 1 frame per scene-change for OCR (Engine 24).

## 2. System Design & Architecture
```mermaid
graph TD
    A[Video File URI] --> B{Video Analysis Engine}
    B --> C[MediaMetadataRetriever API]
    C -->|Extract Audio Track| D[Engine 03: STT Transcription]
    C -->|Extract Keyframes| E[Engine 24: OCR Scan]
    D --> F[Aggregate Video Context JSON]
    E --> F
    F --> G[System 08: Memory DB]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **FileTool / GalleryTool:** Passes the URI of the video to be analyzed.

**Outputs Sent To:**
- **System 08 (Memory):** Saves the transcript and key text extracted from the video for future search.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `MediaMetadataRetriever`, `MediaExtractor`.

**Core Interfaces (Kotlin):**
```kotlin
class VideoAnalysisEngine(private val stt: SpeechToTextEngine, private val ocr: OcrEngine) {
    
    suspend fun analyze(uri: Uri): VideoContext {
        val retriever = MediaMetadataRetriever()
        try {
            retriever.setDataSource(appContext, uri)
            
            // 1. Extract thumbnail at halfway point for OCR
            val timeMs = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLong() ?: 0
            val frame = retriever.getFrameAtTime((timeMs / 2) * 1000)
            val ocrText = ocr.extractTextFromBitmap(frame)
            
            // 2. Transcribe Audio (Demuxing)
            val extractor = MediaExtractor()
            extractor.setDataSource(appContext, uri, null)
            var audioTrackIndex = -1
            for (i in 0 until extractor.trackCount) {
                val format = extractor.getTrackFormat(i)
                val mime = format.getString(MediaFormat.KEY_MIME)
                if (mime?.startsWith("audio/") == true) {
                    audioTrackIndex = i
                    break
                }
            }
            
            val audioTranscript = if (audioTrackIndex != -1) {
                extractor.selectTrack(audioTrackIndex)
                // Buffer extraction and pass to Engine 03 (STT)
                stt.transcribeAudioStream(extractor)
            } else {
                "No audio track found."
            }
            extractor.release()
            
            return VideoContext(
                duration = timeMs,
                ocrText = ocrText,
                transcript = audioTranscript
            )
        } finally {
            retriever.release()
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Unsupported Codec**
  - *Trigger:* Video is in an obscure format (e.g., `.mkv` with unparseable audio).
  - *Fallback:* Fails gracefully. Logs an error and informs the LLM: "Cannot analyze video. Codec unsupported by hardware."
