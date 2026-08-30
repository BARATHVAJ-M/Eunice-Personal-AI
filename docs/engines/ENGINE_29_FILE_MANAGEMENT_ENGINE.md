# ENGINE 29: FILE MANAGEMENT ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The File Management Engine provides EUNICE with programmatic control over the Android file system. It allows EUNICE to find, move, rename, delete, and duplicate files on behalf of the user.

**Working Model:**
- Uses standard Java `File` APIs and Android `MediaStore`/`Storage Access Framework (SAF)` APIs.
- Operates under the strict governance of Engine 13 (Risk Engine), meaning destructive actions (Delete/Move) are flagged as HIGH RISK and require confirmation.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 Tool Request] --> B{File Management Engine}
    B -->|Requires Android 10+ Scoped Storage| C{Is it in App Specific Dir?}
    C -->|Yes| D[Execute standard File API]
    C -->|No| E[Execute MediaStore API / SAF]
    D --> F[Return Success]
    E -->|Needs SAF Permission| G[Trigger System 13 UI Intent]
    E -->|Has Permission| F
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 07 (Tool Registry):** Receives the `FileTool` execution payload.

**Outputs Sent To:**
- **System 08 (Memory):** Notifies memory if a file path has changed, so the Vector Database can update the provenance metadata of its chunks.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class FileManagementEngine(private val context: Context) {
    
    fun searchFiles(fileName: String, directory: String? = null): List<String> {
        // Execute recursive search or MediaStore query
        return listOf("/sdcard/Download/invoice.pdf")
    }

    fun deleteFile(path: String): Boolean {
        // High Risk Action - Should only be called after Engine 14 Confirmation
        val file = File(path)
        return if (file.exists()) file.delete() else false
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Scoped Storage Blocking**
  - *Trigger:* Android 11+ blocks direct `File.delete()` on a file created by another app (e.g., a photo taken by the default Camera).
  - *Fallback:* Engine catches the `SecurityException`. It must generate a `PendingIntent` requesting the user to tap "Allow" on a system dialog via `MediaStore.createDeleteRequest()`. EUNICE will speak: "I need your manual permission on the screen to delete that file."
