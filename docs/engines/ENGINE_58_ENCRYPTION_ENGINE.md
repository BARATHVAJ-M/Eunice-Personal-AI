# ENGINE 58: ENCRYPTION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Secures EUNICE's Memory databases. Since the Vector DB (Engine 20) and SQLite DB (Engine 19) contain the user's entire life context, they must be encrypted at rest so that if the phone is rooted or stolen, the data cannot be extracted.

**Working Model:**
- Generates a master key stored in the Android hardware `KeyStore`.
- Encrypts the SQLite/ObjectBox databases using AES-GCM-256.

## 2. System Design & Architecture
```mermaid
graph LR
    A[Database Write] --> B[Encryption Engine]
    B --> C[Fetch KeyStore Key]
    C --> D[Encrypt payload]
    D --> E[(Storage)]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 19 / 20:** Passing raw bytes to be written.

**Outputs Sent To:**
- **Engine 19 / 20:** Passing decrypted bytes back on read.

## 4. Implementation Logic & Code Structure
**Dependencies:** `androidx.security:security-crypto`.

**Core Interfaces (Kotlin):**
```kotlin
class EncryptionEngine(private val context: Context) {
    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
        .build()

    fun getEncryptedSharedPreferences(): SharedPreferences {
        return EncryptedSharedPreferences.create(
            context,
            "eunice_secure_prefs",
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
    }
    
    // Returns key to pass to SQLCipher / ObjectBox for full DB encryption
    fun getDatabaseEncryptionKey(): ByteArray {
        // Implementation logic
        return byteArrayOf()
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: KeyStore Wipe**
  - *Trigger:* Android OS updates or factory resets sometimes wipe the KeyStore.
  - *Fallback:* All local databases become permanently unreadable. EUNICE must detect the decryption failure, delete the corrupted/locked databases, apologize to the user, and start building memory from scratch (or pull from Engine 59 Backup).
