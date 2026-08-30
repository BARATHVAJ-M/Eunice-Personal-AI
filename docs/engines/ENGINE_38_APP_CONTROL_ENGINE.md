# ENGINE 38: APP CONTROL ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The App Control Engine allows EUNICE to launch installed applications on the device. 

**Working Model:**
- Maps natural language app names ("Insta", "WhatsApp") to their exact Android Package Names (`com.instagram.android`).
- Fires `LaunchIntents` to open them seamlessly.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 01 specifies 'Instagram'] --> B{App Control Engine}
    B --> C[Query PackageManager for installed apps]
    C -->|Fuzzy Match 'Insta' to package| D[com.instagram.android]
    D --> E[Get Launch Intent]
    E --> F[Start Activity]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM) or Engine 06 (Intent Router).**

**Outputs Sent To:**
- **Android OS:** Launch Intents.

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class AppControlEngine(private val context: Context) {
    private val pm = context.packageManager
    
    fun openApp(appName: String): ExecutionResult {
        // 1. Get all installed apps
        val packages = pm.getInstalledApplications(PackageManager.GET_META_DATA)
        
        // 2. Fuzzy match the requested name against app labels
        val targetApp = packages.find { 
            pm.getApplicationLabel(it).toString().equals(appName, ignoreCase = true) 
        } ?: return ExecutionResult.Failure("App not found")

        // 3. Launch
        val intent = pm.getLaunchIntentForPackage(targetApp.packageName)
        if (intent != null) {
            context.startActivity(intent)
            return ExecutionResult.Success("Opened ${pm.getApplicationLabel(targetApp)}")
        }
        return ExecutionResult.Failure("Cannot launch app")
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: App Not Installed**
  - *Trigger:* User says "Open Netflix", but it isn't installed.
  - *Fallback:* The engine detects a null package match. Instead of failing outright, it pivots to opening the Google Play Store search page for that specific app.
