# ENGINE 23: DOCUMENT ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Document Engine gives EUNICE the ability to read and index your local files (PDFs, Word docs, text files). When you download a new file, this engine parses the text and feeds it into the Vector Database so EUNICE can answer questions about it later.

**Working Model:**
- Runs primarily in the background when the device is idle or charging.
- Parses PDF/DOCX byte streams into raw text chunks.

## 2. System Design & Architecture
```mermaid
graph TD
    A[New File Downloaded] --> B[System 12 triggers Document Engine]
    B --> C{File Type Switch}
    C -->|PDF| D[Apache PDFBox port]
    C -->|TXT| E[Standard I/O Reader]
    C -->|DOCX| F[Apache POI port]
    D --> G[Chunk Text into 500-word blocks]
    E --> G
    F --> G
    G --> H[Send to Engine 21 for Embedding & Storage]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **System 12 (Event Bus):** Alerts the engine when `DownloadManager` finishes a download.
- **Engine 29 (File Manager):** Passes URI paths to specific documents.

**Outputs Sent To:**
- **Engine 21 (Embeddings):** Sends parsed text chunks.

## 4. Implementation Logic & Code Structure
**Dependencies:** `TomRoush/PdfBox-Android` or similar Java text extraction libraries.

**Core Interfaces (Kotlin):**
```kotlin
class DocumentEngine(private val context: Context) {
    fun parseDocument(uri: Uri): List<String> {
        val mimeType = context.contentResolver.getType(uri)
        val text = when (mimeType) {
            "application/pdf" -> parsePdf(uri)
            "text/plain" -> parseTxt(uri)
            else -> throw UnsupportedOperationException("File type not supported")
        }
        return chunkText(text, maxWords = 500)
    }

    private fun chunkText(text: String, maxWords: Int): List<String> {
        // Splitting logic keeping paragraph semantics intact
        return listOf() 
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: OOM on Large PDF**
  - *Trigger:* Trying to load a 1000-page PDF entirely into RAM for parsing.
  - *Fallback:* The Document Engine must use strict Stream-based reading, extracting and chunking one page at a time, flushing RAM before proceeding to the next page.
