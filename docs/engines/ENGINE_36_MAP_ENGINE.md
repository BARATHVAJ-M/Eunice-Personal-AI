# ENGINE 36: MAP ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Map Engine handles location-based queries and navigation. Because driving interfaces are highly optimized and visually complex, EUNICE does not attempt to draw maps itself. Instead, it calculates routes and hands them off to the Android OS (Google Maps).

**Working Model:**
- Purely API-driven (Tier 1/2).
- Extracts locations from user text and converts them into standardized Google Maps Intents.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 Tool Request] --> B{Map Engine}
    B -->|'Navigate to X'| C[Format geo:0,0?q=X Intent]
    B -->|'Find nearby Y'| D[Format geo:0,0?q=Y Intent]
    C --> E[StartActivity Google Maps]
    D --> E
    E --> F[Return Success to EUNICE]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM):** Needs a place to navigate to.
- **Engine 11 (Context):** The user's current GPS coordinates (if routing from current location).

**Outputs Sent To:**
- **Android OS:** Navigation Intents.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class MapEngine(private val context: Context) {
    
    fun startNavigation(destination: String) {
        val gmmIntentUri = Uri.parse("google.navigation:q=${Uri.encode(destination)}")
        val mapIntent = Intent(Intent.ACTION_VIEW, gmmIntentUri).apply {
            setPackage("com.google.android.apps.maps")
            flags = Intent.FLAG_ACTIVITY_NEW_TASK
        }
        
        try {
            context.startActivity(mapIntent)
        } catch (e: ActivityNotFoundException) {
            // Fallback to browser if Maps isn't installed
            val webUri = Uri.parse("https://www.google.com/maps/dir/?api=1&destination=${Uri.encode(destination)}")
            context.startActivity(Intent(Intent.ACTION_VIEW, webUri))
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Ambiguous Destination**
  - *Trigger:* LLM provides a vague location ("Take me to the store").
  - *Fallback:* If Google Maps cannot resolve the exact query, the OS handles the ambiguity natively by presenting a list of nearby stores to the user. EUNICE's job is simply to execute the handoff successfully.
