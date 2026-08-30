# ENGINE 37: MEDIA ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Media Engine allows EUNICE to control audio/video playback across the device. Rather than integrating with every single app's proprietary SDK (Spotify, YouTube, Apple Music), it hooks into the universal Android `MediaSession` APIs.

**Working Model:**
- Operates in Tier 1.
- Sends universal transport controls (Play, Pause, Skip) to whatever media player is currently active in the OS.
- Can initiate specific searches if supported by the target app (e.g., "Play X on Spotify").

## 2. System Design & Architecture
```mermaid
graph TD
    A[User Command: 'Pause the music'] --> B[Intent Router]
    B --> C{Media Engine}
    C --> D[Query Android MediaSessionManager]
    D -->|Find Active Session| E[Send KEYCODE_MEDIA_PAUSE]
    E --> F[Music Pauses]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 06 (Intent Router):** Intercepts simple commands like "Skip track" without waking the LLM.

**Outputs Sent To:**
- **Android OS:** `MediaController` commands.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `MediaSessionManager`.

**Core Interfaces (Kotlin):**
```kotlin
class MediaEngine(private val context: Context) {
    
    fun sendTransportControl(command: MediaCommand): Boolean {
        // High-level abstraction for KeyEvent injection
        val audioManager = context.getSystemService(AudioManager::class.java)
        
        val keyCode = when (command) {
            MediaCommand.PLAY_PAUSE -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
            MediaCommand.NEXT -> KeyEvent.KEYCODE_MEDIA_NEXT
            MediaCommand.PREVIOUS -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
        }
        
        audioManager.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, keyCode))
        audioManager.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, keyCode))
        return true
    }

    fun playSpecificSong(songName: String, appPackage: String = "com.spotify.music") {
        val intent = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).apply {
            putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/audio")
            putExtra(SearchManager.QUERY, songName)
            setPackage(appPackage)
            flags = Intent.FLAG_ACTIVITY_NEW_TASK
        }
        context.startActivity(intent)
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: No Active Session**
  - *Trigger:* User says "Pause" but no music is playing and no session is active.
  - *Fallback:* The `MediaEngine` fails silently, returning a standard `Success` to the user so EUNICE doesn't annoyingly explain that nothing is playing.
