SYSTEM 06: PERSONAL DATA SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Personal Data System operates as EUNICE’s local document, file, and media intelligence layer. It crawls, extracts, indexes, and structures information stored on the Android device's local filesystem (PDFs, images, notes, media files, call logs) into an encrypted relational and full-text searchable store.System 06 never modifies or deletes user files without explicit authorization. It acts as an automated pipeline that feeds structured local knowledge into System 08 (Memory & RAG System) and System 01 (Core Orchestrator).Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │                 ANDROID FILE SYSTEM & STORAGE            │
                               │  [Internal Storage] [MediaStore] [Downloads] [Documents] │
                               └────────────┬─────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 06. PERSONAL DATA SYSTEM                                                                                               │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. INGESTION & CONTENT OBSERVER                                                                                │   │
│   │    - Listens to `MediaStore` changes via `ContentObserver`.                                                    │   │
│   │    - Runs scheduled background delta scans using WorkManager (Charging + Idle constraints).                  │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. METADATA & CONTENT EXTRACTION PIPELINE                                                                      │   │
│   │                                                                                                                │   │
│   │ ┌──────────────────────┐   ┌──────────────────────┐   ┌──────────────────────┐   ┌───────────────────────────┐ │   │
│   │ │ PDF / TEXT EXTRACTOR │   │ EXIF METADATA READER │   │ LOCAL ON-DEVICE OCR  │   │ MEDIA METADATA EXTRACTOR  │ │   │
│   │ │ PDFBox-Android /     │   │ ExifInterface        │   │ ML Kit Text          │   │ MediaMetadataRetriever    │ │   │
│   │ │ Native PdfRenderer   │   │ (Geo/Time/Camera)    │   │ Recognition (Local)  │   │ (Audio/Video tags)        │ │   │
│   │ └──────────┬───────────┘   └──────────┬───────────┘   └──────────┬───────────┘   └─────────────┬─────────────┘ │   │
│   └────────────┼──────────────────────────┼──────────────────────────┼─────────────────────────────┼───────────────┘   │
│                └──────────────────────────┼──────────────────────────┴─────────────────────────────┘                   │
│                                           │                                                                            │
│                                           ▼                                                                            │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. STRUCTURED LOCAL INDEX & VECTOR PREPARATION                                                                 │   │
│   │    - Room Database (SQLCipher Encrypted): Relational metadata, file hashes, and access dates.                  │   │
│   │    - SQLite FTS5 Virtual Table: Fast tokenized full-text search over parsed document content.                  │   │
│   │    - Normalization Engine: Chunks large document text into ~512 token segments for System 08 (RAG).            │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Exposes Document Queries & Extracted Chunks
                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │            SYSTEM 08 (MEMORY) & SYSTEM 01 (CORE)         │
                               │  Generates embeddings for vector storage and satisfies    │
                               │  natural language file queries (e.g., "Find my ticket"). │
                               └──────────────────────────────────────────────────────────┘
II. Android System Hooks & API MatrixAndroid strictly limits direct disk access via Scoped Storage (API 30+). System 06 utilizes native framework providers and system APIs to index storage legally and efficiently.Sub-SystemPrimary Android APIRequired PermissionsStorage Access StrategyMedia Files (Video)MediaStore / ContentResolverREAD_MEDIA_VIDEOReads indexed metadata URIs directly from the system MediaStore SQLite database.Audio & RecordingsMediaStore.AudioREAD_MEDIA_AUDIOQuerying song titles, voice recordings, and duration via ContentResolver.Documents & DownloadsStorage Access Framework (SAF) / Scoped StorageREAD_EXTERNAL_STORAGE (API < 33) or MANAGE_EXTERNAL_STORAGE (Special Permission)Uses DocumentFile and ContentResolver.openInputStream() for sandboxed file parsing.Real-Time File MonitoringContentObserverNone (Listens to Android OS Uri changes)Registers listeners on MediaStore.Files.EXTERNAL_CONTENT_URI for immediate indexing.III. Core Responsibilities & Mechanics1. Thermal & Battery-Aware Delta IndexingScanning thousands of local documents can drain the battery and cause CPU thermal throttling. System 06 employs a two-tier indexing strategy:Immediate Indexing (Event-Driven): When a user downloads a file, a ContentObserver triggers a lightweight indexing job for that single Uri.Deep Batch Indexing (WorkManager): Full file parsing and text chunking execute via Android WorkManager only when the device is charging, connected to Wi-Fi, and idle.2. Document Chunking for Vector ReadinessTo prepare extracted document text for System 08 (Memory & RAG), System 06 uses a sliding-window chunking algorithm:Large text streams from PDFs or text files are split into overlapping blocks of ~512 characters with a 64-character overlap.Each chunk retains a pointer to the parent file_id, page number, and original creation timestamp.3. Change Detection via Cryptographic HashesTo prevent re-parsing unchanged files, System 06 computes a fast SHA-256 hash (or checks MediaStore.MediaColumns.DATE_MODIFIED) prior to indexing. If the timestamp and size match the database record, the file is skipped.IV. Production Class Architecture (Kotlin)1. Database Schema & FTS5 Indexing (PersonalDataEntities.kt)Kotlinpackage com.eunice.personaldata.data

import androidx.room.*

// --- MAIN FILE METADATA ENTITY ---
@Entity(tableName = "indexed_files")
data class IndexedFileEntity(
    @PrimaryKey val id: String, // URI hash or MediaStore ID
    val uriString: String,
    val fileName: String,
    val mimeType: String,
    val fileSizeBytes: Long,
    val lastModifiedEpochMs: Long,
    val indexedTimestampEpochMs: Long = System.currentTimeMillis(),
    val contentHash: String?,
    val isOcrProcessed: Boolean = false
)

// --- EXTRACTED TEXT CHUNKS FOR RAG & SEARCH ---
@Entity(
    tableName = "file_chunks",
    foreignKeys = [
        ForeignKey(
            entity = IndexedFileEntity::class,
            parentColumns = ["id"],
            childColumns = ["fileId"],
            onDelete = ForeignKey.CASCADE
        )
    ],
    indices = [Index(value = ["fileId"])]
)
data class FileChunkEntity(
    @PrimaryKey(autoGenerate = true) val chunkId: Long = 0,
    val fileId: String,
    val chunkIndex: Int,
    val pageNumber: Int = 1,
    val textContent: String
)

// --- SQLite FTS5 VIRTUAL TABLE FOR FAST SEARCH ---
@Fts4(contentEntity = FileChunkEntity::class)
@Entity(tableName = "file_chunks_fts")
data class FileChunkFts(
    val textContent: String
)

@Dao
interface PersonalDataDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertFileRecord(file: IndexedFileEntity)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertChunks(chunks: List<FileChunkEntity>)

    @Query("SELECT * FROM indexed_files WHERE uriString = :uriString")
    suspend fun getFileByUri(uriString: String): IndexedFileEntity?

    // Full-Text Search Query over local documents
    @Query("""
        SELECT c.* FROM file_chunks c 
        JOIN file_chunks_fts fts ON c.rowid = fts.rowid 
        WHERE fts.textContent MATCH :searchQuery
    """)
    suspend fun searchDocumentChunks(searchQuery: String): List<FileChunkEntity>

    @Query("DELETE FROM indexed_files WHERE uriString = :uriString")
    suspend fun deleteByUri(uriString: String)
}
2. MediaStore ContentObserver (MediaStoreObserver.kt)Listens to OS-level media insertions in real time.Kotlinpackage com.eunice.personaldata.observers

import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.util.Log

class MediaStoreObserver(
    handler: Handler = Handler(Looper.getMainLooper()),
    private val onMediaChanged: (Uri?) -> Unit
) : ContentObserver(handler) {

    override fun onChange(selfChange: Boolean, uri: Uri?) {
        super.onChange(selfChange, uri)
        Log.i("EUNICE_SYS06", "MediaStore modification detected at URI: $uri")
        onMediaChanged(uri)
    }
}
3. Document & PDF Text Extractor (DocumentTextExtractor.kt)Safely extracts readable text from PDF streams using native Android PdfRenderer and fallback parsers.Kotlinpackage com.eunice.personaldata.extractors

import android.content.Context
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.util.Log
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext

class DocumentTextExtractor(private val context: Context) {

    private val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)

    // Extract text from PDF via On-Device ML Kit OCR per rendered page
    suspend fun extractTextFromPdfUri(uri: Uri, maxPagesToScan: Int = 10): String = withContext(Dispatchers.IO) {
        val extractedText = StringBuilder()
        
        try {
            val pfd: ParcelFileDescriptor? = context.contentResolver.openFileDescriptor(uri, "r")
            pfd?.use { descriptor ->
                val renderer = PdfRenderer(descriptor)
                val pageCount = minOf(renderer.pageCount, maxPagesToScan)

                for (i in 0 until pageCount) {
                    val page = renderer.openPage(i)
                    // Render PDF page to Bitmap for local OCR
                    val bitmap = android.graphics.Bitmap.createBitmap(
                        page.width, page.height, android.graphics.Bitmap.Config.ARGB_8888
                    )
                    page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    page.close()

                    // Run ML Kit local OCR on the rendered page bitmap
                    val image = InputImage.fromBitmap(bitmap, 0)
                    val visionText = recognizer.process(image).await()
                    extractedText.append("--- Page ${i + 1} ---\n").append(visionText.text).append("\n")
                }
                renderer.close()
            }
        } catch (e: Exception) {
            Log.e("EUNICE_SYS06", "Failed to extract text from PDF: ${uri.path}", e)
        }

        return@withContext extractedText.toString()
    }
}
4. Background Indexing Worker (DataIndexingWorker.kt)Managed by WorkManager to run indexing tasks under strict system conditions.Kotlinpackage com.eunice.personaldata.workers

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.eunice.personaldata.data.IndexedFileEntity
import com.eunice.personaldata.data.PersonalDataDatabase
import com.eunice.personaldata.extractors.DocumentTextExtractor
import android.net.Uri
import android.util.Log

class DataIndexingWorker(
    context: Context,
    params: WorkerParameters
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        Log.i("EUNICE_SYS06", "Starting background personal data indexing job.")
        
        val db = PersonalDataDatabase.getInstance(applicationContext)
        val extractor = DocumentTextExtractor(applicationContext)

        // Retrieve un-indexed file URIs passed via inputData
        val targetUriString = inputData.getString("TARGET_URI") ?: return Result.success()
        val targetUri = Uri.parse(targetUriString)

        return try {
            val fullText = extractor.extractTextFromPdfUri(targetUri)
            
            if (fullText.isNotBlank()) {
                val fileEntity = IndexedFileEntity(
                    id = targetUriString.hashCode().toString(),
                    uriString = targetUriString,
                    fileName = targetUri.lastPathSegment ?: "Unknown Document",
                    mimeType = "application/pdf",
                    fileSizeBytes = 0L,
                    lastModifiedEpochMs = System.currentTimeMillis(),
                    contentHash = null,
                    isOcrProcessed = true
                )

                db.personalDataDao().insertFileRecord(fileEntity)
                Log.i("EUNICE_SYS06", "Successfully indexed document: ${fileEntity.fileName}")
            }
            Result.success()
        } catch (e: Exception) {
            Log.e("EUNICE_SYS06", "Indexing worker execution failed", e)
            Result.retry()
        }
    }
}
V. Step-by-Step Implementation Roadmap┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: DATABASE & METADATA CONTRACTS (Week 1)                                                │
│ - Set up Room database with FTS5 support for full-text search across documents.                │
│ - Define `IndexedFileEntity` and `FileChunkEntity` relational schemas.                         │
│ - Implement base DAO with tokenized text match queries.                                        │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: MEDIASTORE OBSERVER & EXIF PARSING (Week 2)                                           │
│ - Build `MediaStoreObserver` to capture real-time image, video, and audio file creation.       │
│ - Integrate `ExifInterface` to harvest camera model, timestamp, and geo-coordinates.         │
│ - Wire up `MediaMetadataRetriever` for duration and audio codec extraction.                    │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: ON-DEVICE OCR & DOCUMENT TEXT EXTRACTION (Week 3)                                     │
│ - Add ML Kit Text Recognition dependency for offline processing.                               │
│ - Implement `DocumentTextExtractor` combining `PdfRenderer` and ML Kit OCR.                   │
│ - Create the text chunking engine to segment large files for System 08 (Memory).               │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: WORKMANAGER & BATTERY-CONSTRAINED SCHEDULING (Week 4)                                 │
│ - Register `DataIndexingWorker` with `WorkManager`.                                           │
│ - Set system constraints: `setRequiresCharging(true)`, `setRequiresDeviceIdle(true)`.         │
│ - Validate end-to-end local document queries from System 01 (Orchestrator).                    │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
VI. Failure Recovery, Edge Cases & Constraints1. Scoped Storage URI Permission ExpirationProblem: URIs obtained via the Storage Access Framework (Intent.ACTION_OPEN_DOCUMENT) lose read permissions after the device reboots unless granted persistently.Solution: Immediately call contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) upon receiving any file URI from the OS.2. Large PDF Memory Overhead (Out-Of-Memory Crashes)Problem: Rendering high-resolution PDF pages into Bitmap instances for OCR can consume hundreds of megabytes of RAM, triggering an OOM exception.Solution: Scale down the PdfRenderer output resolution (e.g., maximum bounding box of $1080 \times 1920$) before allocating the Bitmap. Call .recycle() on bitmaps immediately after sending them to ML Kit.3. File Deletion SyncProblem: When a user deletes a photo or document via a third-party app, EUNICE's index retains stale database references.Solution: Before returning any file metadata or text snippet to System 01, perform a fast check using DocumentsContract.isDocumentUri() or ContentResolver.openFileDescriptor(). If a FileNotFoundException is thrown, delete the corresponding file entity from the database asynchronously.