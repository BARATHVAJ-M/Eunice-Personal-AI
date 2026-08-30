# ENGINE 67: ACCESSIBILITY ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Accessibility Engine uses Android's powerful `AccessibilityService` to allow EUNICE to "see" what is on the screen and interact with UI elements that don't have public APIs (e.g., clicking a specific button in a random app).

**Working Model:**
- Operates in Tier 1.
- Requires explicit, dangerous user permission (`BIND_ACCESSIBILITY_SERVICE`).
- Can read the screen DOM (View nodes) and dispatch swipe/click gestures.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 06 / UI Agent] --> B[Accessibility Engine]
    B --> C{Check Accessibility Permission}
    C -->|Granted| D[Query AccessibilityNodeInfo root]
    D --> E[Search for Node containing text 'Send']
    E -->|Node Found| F[Dispatch Click Action]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **UI Interaction Agents:** Passing coordinates or View IDs to click.
- **Engine 01 (LLM):** "Read what is on my screen."

**Outputs Sent To:**
- **Engine 01 (LLM):** Returning a textual tree of the current screen.
- **Android OS:** Dispatching UI clicks.

## 4. Implementation Logic & Code Structure
**Dependencies:** Android `AccessibilityService`.

**Core Interfaces (Kotlin):**
```kotlin
class EuniceAccessibilityService : AccessibilityService() {
    
    fun clickTextOnScreen(text: String): Boolean {
        val rootNode = rootInActiveWindow ?: return false
        val nodes = rootNode.findAccessibilityNodeInfosByText(text)
        
        for (node in nodes) {
            if (node.isClickable) {
                node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                return true
            } else if (node.parent?.isClickable == true) {
                node.parent.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                return true
            }
        }
        return false
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}
}
```

## 5. Failure Cases & Fallbacks
- **CRITICAL FAILURE: FLAG_SECURE Screens**
  - *Trigger:* Trying to read the screen in a banking app or Netflix where `FLAG_SECURE` blocks screenshots and accessibility parsing.
  - *Fallback:* `rootInActiveWindow` returns null. EUNICE must detect this and immediately inform the user: "Sir, the current app is blocking my vision for security reasons. I cannot assist you here."
