# ENGINE 12: PERMISSION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Permission Engine is the central authority for checking if EUNICE has the legal Android OS right to perform an action. Before any Tool is executed, this engine verifies that the app holds the required Android permissions (e.g., `READ_CONTACTS`, `SEND_SMS`).

**Working Model:**
- Operates entirely in Tier 1 (Zero-LLM).
- Maintains a real-time mapping of Tools to Android Manifest Permissions.
- If a permission is missing, it triggers a UI/Voice flow asking the user to grant it.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Tool Registry requests execution] --> B{Permission Engine}
    B --> C[Check ContextCompat.checkSelfPermission]
    C -->|Granted| D[Return SUCCESS]
    C -->|Denied| E[Pause Execution]
    E --> F[Trigger System 13 UI Permission Request]
    F -->|User Accepts| D
    F -->|User Denies| G[Return FAILURE to Engine 01]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 07 (Tool Registry):** Sends the requested `EuniceTool` object.

**Outputs Sent To:**
- **System 13 (UI):** Sends a payload to launch standard Android permission dialogs (e.g., `ActivityResultContracts.RequestPermission()`).

## 4. Implementation Logic & Code Structure
**Core Interfaces (Kotlin):**
```kotlin
class PermissionEngine(private val context: Context) {
    fun hasPermission(permission: String): Boolean {
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
    }

    fun validateTool(tool: EuniceTool): Boolean {
        for (perm in tool.requiredPermissions) {
            if (!hasPermission(perm)) {
                requestPermissionFromUser(perm)
                return false
            }
        }
        return true
    }
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: Permanent Denial (Don't Ask Again)**
  - *Trigger:* The user previously denied a permission and checked "Don't ask again."
  - *Fallback:* The Android OS will instantly return DENIED without showing a popup. The Permission Engine must detect this state (`shouldShowRequestPermissionRationale == false`) and instead route the user directly to the Android System Settings page via an Intent, accompanied by a TTS prompt explaining why it's necessary.
