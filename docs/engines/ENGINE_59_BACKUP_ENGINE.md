# ENGINE 59: BACKUP & RESTORE ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Allows the user to port their EUNICE "Brain" to a new phone. This engine packages the encrypted Vector DB, SQLite DB, and Preferences into a single encrypted archive and syncs it to the user's personal Google Drive.

**Working Model:**
- Runs via Engine 44 (Background Worker) weekly when charging and on Wi-Fi.
- Never sends data to a central developer server. Only uses the user's personal cloud.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Weekly Trigger] --> B{Backup Engine}
    B --> C[Zip Engine 19, 20, 42 files]
    C --> D[Encrypt Zip with User Password]
    D --> E[Upload to Google Drive AppFolder API]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 44 (Worker):** Triggers the backup.

**Outputs Sent To:**
- **System 13 (UI):** Shows a "Last Backed Up" timestamp in settings.

## 4. Implementation Logic & Code Structure
**Dependencies:** Google Drive REST API.

**Core Interfaces (Kotlin):**
```kotlin
class BackupEngine(private val context: Context) {
    
    suspend fun performBackup(userPassword: String): Boolean {
        // 1. Gather files (Vector DB, SQLite, Prefs)
        // 2. Compress to .zip
        // 3. Encrypt using Argon2 + ChaCha20Poly1305 derived from userPassword
        // 4. Upload to Drive `appDataFolder`
        return true
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Out of Drive Space**
  - *Trigger:* Google Drive is full.
  - *Fallback:* Upload fails with `HTTP 403 Quota Exceeded`. EUNICE drops a silent notification: "Sir, your Google Drive is full. I cannot backup my memory until you clear space."
