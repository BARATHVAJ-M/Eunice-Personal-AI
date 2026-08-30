SYSTEM 05: DEVICE & APP CONTROL SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Device & App Control System is the physical "hands" of EUNICE. It translates high-level intents from the Orchestrator into concrete actions on the Android device.To maximize speed and reliability, this system strictly enforces a Two-Lane Execution Policy: it will always attempt to execute a command via Native Android APIs (Lane 1) before falling back to computationally expensive UI screen automation (Lane 2).Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │               COMMAND FROM SYSTEM 01 (CORE)              │
                               │  [Launch App] [Change Settings] [Tap UI Button] [Swipe]  │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │
                                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 05. DEVICE & APP CONTROL SYSTEM                                                                                        │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. ACTION ROUTER & VALIDATOR                                                                                   │   │
│   │    - Determines if the requested action can be done natively or requires screen scraping.                      │   │
│   └───────────────────────────────┬───────────────────────────────────────────────┬────────────────────────────────┘   │
│                                   │                                               │                                    │
│         ┌─────────────────────────┴─────────────────────────┐   ┌─────────────────┴────────────────────────────────┐   │
│         ▼ [LANE 1: NATIVE SYSTEM CONTROLS - FAST]           │   │ ▼ [LANE 2: ACCESSIBILITY AUTOMATION - SLOW]      │   │
│ ┌───────────────┐ ┌───────────────┐ ┌───────────────┐       │   │ ┌──────────────────────────────────────────────┐ │   │
│ │ APP LAUNCHER  │ │ MEDIA CONTROL │ │ DEVICE STATUS │       │   │ │ EuniceAccessibilityService                   │ │   │
│ │ PackageManager│ │ MediaSession- │ │ AudioManager  │       │   │ │ - Runs persistently in the background.       │ │   │
│ │ API           │ │ Manager       │ │ Settings API  │       │   │ └──────────────────────┬───────────────────────┘ │   │
│ └───────────────┘ └───────────────┘ └───────────────┘       │   │                        │                         │   │
│         │                 │                 │               │   │                        ▼                         │   │
│         ▼                 ▼                 ▼               │   │ ┌──────────────────────────────────────────────┐ │   │
│ ┌───────────────────────────────────────────────────┐       │   │ │ UI Node Extraction Engine (DOM Builder)      │ │   │
│ │ Native Intent Broadcast / Method Invocation       │       │   │ │ - Converts View hierarchy into structured XML│ │   │
│ └───────────────────────────────────────────────────┘       │   │ └──────────────────────┬───────────────────────┘ │   │
│                           │                                 │   │                        │                         │   │
│                           │                                 │   │                        ▼                         │   │
│                           │                                 │   │ ┌──────────────────────────────────────────────┐ │   │
│                           │                                 │   │ │ Gesture & Interaction Dispatcher             │ │   │
│                           │                                 │   │ │ - Executes clicks, text input, and swipes.   │ │   │
│                           │                                 │   │ └──────────────────────┬───────────────────────┘ │   │
└───────────────────────────┼─────────────────────────────────┘   └────────────────────────┼─────────────────────────┘   │
                            │                                                              │                             │
                            ▼                                                              ▼                             │
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 3. EXECUTION FEEDBACK LOOP                                                                                             │
│    - Verifies if the App launched, the Setting changed, or the UI node was successfully clicked.                       │
│    - Returns Result Payload back to System 01 (Orchestrator).                                                          │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
II. Android System Hooks & API MatrixSub-SystemAndroid Primary APIRequired System PermissionsExecution StrategyAccessibility (UI)AccessibilityServiceBIND_ACCESSIBILITY_SERVICE (Requires User Toggle in Settings)Overrides onAccessibilityEvent() to read AccessibilityNodeInfo trees. Uses performAction() to click/type.GesturesAccessibilityService.GestureResultCallbackBIND_ACCESSIBILITY_SERVICEUses dispatchGesture() for raw XY coordinate swiping and tapping (useful for apps hiding View IDs).App LaunchingPackageManagerQUERY_ALL_PACKAGESQueries package names and launches standard startActivity() Intents.Media ControlsAudioManager / MediaControllerMODIFY_AUDIO_SETTINGSIntercepts active playback sessions to programmatically inject Play/Pause/Skip events.System SettingsSettings.System / WifiManagerWRITE_SETTINGSAdjusts brightness, volume, and toggles hardware radios (where Android version permits).III. Core Responsibilities & Mechanics1. The Accessibility "DOM" (PrivateAgent Methodology)Relying on computer vision to "look" at the screen and guess where to tap is extremely slow and battery-intensive. Instead, Android's AccessibilityService exposes the entire screen hierarchy as a tree of AccessibilityNodeInfo objects (similar to an HTML DOM).System 05 traverses this tree and filters for interactive elements (clickable, scrollable, editable), creating a lightweight JSON or XML map. System 01's LLM reads this map, finds the target (e.g., text="Send", id="com.whatsapp:id/send"), and tells System 05 exactly which node to click.2. Multi-Step UI Automation (Task Recovery)UI automation is fragile. The screen takes time to load, or popups interrupt the flow. System 05 implements an Assertion & Polling mechanism. If instructed to click "Confirm Transfer," it does not just click blindly; it polls the screen tree every 200ms up to a timeout limit until the "Confirm Transfer" node explicitly appears, executing the click only when the UI is completely ready.3. Text InjectionInstead of simulating a soft keyboard, System 05 uses AccessibilityNodeInfo.ACTION_SET_TEXT with a Bundle argument to inject text directly into EditText fields instantly, bypassing UI rendering delays.IV. Production Class Architecture (Kotlin)1. The Service Manifest DeclarationYou must declare the service in AndroidManifest.xml and link it to an XML configuration file.XML<service android:name=".services.EuniceAccessibilityService"
         android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE"
         android:exported="true">
    <intent-filter>
        <action android:name="android.accessibilityservice.AccessibilityService" />
    </intent-filter>
    <meta-data android:name="android.accessibilityservice"
               android:resource="@xml/accessibility_service_config" />
</service>

<accessibility-service xmlns:android="http://schemas.android.com/apk/res/android"
    android:accessibilityFeedbackType="feedbackGeneric"
    android:accessibilityFlags="flagDefault|flagRetrieveInteractiveWindows|flagReportViewIds|flagIncludeNotImportantViews"
    android:canRetrieveWindowContent="true"
    android:canPerformGestures="true" />
2. The Accessibility Service Core (EuniceAccessibilityService.kt)This service runs constantly and maintains a static reference to allow the Orchestrator to issue commands to it.Kotlinpackage com.eunice.device.services

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Path
import android.os.Bundle
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.util.Log

class EuniceAccessibilityService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        Log.i("EUNICE_SYS05", "Accessibility Service Connected and Ready.")
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // We do not passively process every event (too heavy). 
        // We only traverse the tree when System 01 requests it.
    }

    override fun onInterrupt() {}

    // --- COMMAND LAYER FOR SYSTEM 01 ---

    fun getActiveScreenNodes(): List<AccessibilityNodeInfo> {
        val rootNode = rootInActiveWindow ?: return emptyList()
        val interactiveNodes = mutableListOf<AccessibilityNodeInfo>()
        traverseNodeTree(rootNode, interactiveNodes)
        return interactiveNodes
    }

    private fun traverseNodeTree(node: AccessibilityNodeInfo, list: MutableList<AccessibilityNodeInfo>) {
        if (node.isClickable || node.isEditable || node.text != null || node.contentDescription != null) {
            list.add(node)
        }
        for (i in 0 until node.childCount) {
            node.getChild(i)?.let { traverseNodeTree(it, list) }
        }
    }

    fun clickNodeByText(targetText: String): Boolean {
        val nodes = rootInActiveWindow?.findAccessibilityNodeInfosByText(targetText)
        if (!nodes.isNullOrEmpty()) {
            for (node in nodes) {
                if (node.isClickable) {
                    node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    return true
                } else {
                    // Sometimes the text view isn't clickable, but its parent container is.
                    node.parent?.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    return true
                }
            }
        }
        return false
    }

    fun injectTextIntoNode(viewId: String, text: String): Boolean {
        val nodes = rootInActiveWindow?.findAccessibilityNodeInfosByViewId(viewId)
        val targetNode = nodes?.firstOrNull { it.isEditable } ?: return false
        
        val arguments = Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text) }
        return targetNode.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, arguments)
    }

    fun performSwipe(startX: Float, startY: Float, endX: Float, endY: Float) {
        val path = Path().apply {
            moveTo(startX, startY)
            lineTo(endX, endY)
        }
        val gesture = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0, 300))
            .build()
        
        dispatchGesture(gesture, null, null)
    }

    companion object {
        var instance: EuniceAccessibilityService? = null
            private set
    }
}
3. Native Device Control Engine (NativeDeviceController.kt)Handles fast-path commands.Kotlinpackage com.eunice.device.engine

import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.net.Uri
import android.provider.Settings
import android.util.Log

class NativeDeviceController(private val context: Context) {

    fun launchApplication(packageName: String): Boolean {
        val intent = context.packageManager.getLaunchIntentForPackage(packageName)
        return if (intent != null) {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            Log.i("EUNICE_SYS05", "Launched package: $packageName")
            true
        } else {
            Log.e("EUNICE_SYS05", "Package not found: $packageName")
            false
        }
    }

    fun setSystemVolume(levelPercent: Int, stream: Int = AudioManager.STREAM_MUSIC) {
        val audioManager = context.getSystemService(AudioManager::class.java)
        val maxVolume = audioManager.getStreamMaxVolume(stream)
        val targetVolume = ((levelPercent / 100f) * maxVolume).toInt()
        audioManager.setStreamVolume(stream, targetVolume, AudioManager.FLAG_SHOW_UI)
    }

    fun toggleFlashlight(turnOn: Boolean) {
        // Implement via CameraManager API
    }
}
V. Step-by-Step Implementation Roadmap┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: NATIVE CONTROLS (Week 1)                                                              │
│ - Implement `NativeDeviceController` for app launching, volume, and media manipulation.        │
│ - Set up package resolution (mapping user speech "Open Insta" to "com.instagram.android").     │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: ACCESSIBILITY FOUNDATION (Week 2)                                                     │
│ - Create `EuniceAccessibilityService`, register it in AndroidManifest, and set up XML config.  │
│ - Implement tree traversal to extract screen elements into a lightweight List structure.       │
│ - Verify service connectivity and handle OS force-unbind scenarios.                            │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: INTERACTION LOGIC (Week 3)                                                            │
│ - Implement `ACTION_CLICK`, `ACTION_SCROLL_FORWARD`, and `ACTION_SET_TEXT`.                    │
│ - Build the Gesture Dispatcher for coordinate-based swiping/tapping.                           │
│ - Test multi-step UI flow (e.g., Open WhatsApp -> Click Search -> Type Name -> Click Result).  │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: ASSERTION & POLLING ENGINE (Week 4)                                                   │
│ - Build the asynchronous polling loop. When System 01 requests a click on a node that isn't    │
│   on screen yet, System 05 waits up to 5 seconds, checking every 200ms before failing.         │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
VI. Failure Recovery, Edge Cases & Constraints1. Modern UI Frameworks (Compose & Flutter)Problem: Applications built using Jetpack Compose or Flutter often do not expose standard Android XML View IDs (e.g., com.app:id/button) to the Accessibility tree.Solution: System 05 must heavily prioritize searching by contentDescription (accessibility labels) and visible text. If both fail, System 05 must calculate the physical bounding box Rect of the screen area and fire a raw coordinate dispatchGesture() tap.2. Secure Windows (FLAG_SECURE)Problem: Banking apps, password managers, and incognito browser tabs use WindowManager.LayoutParams.FLAG_SECURE. Android's kernel strictly prohibits AccessibilityService from reading these screens or interacting with them.Solution: The EuniceAccessibilityService will receive an empty or null root node. System 05 must detect this instantly and return a specific SECURE_WINDOW_BLOCK error to System 01. System 01 then triggers TTS to inform the user: "I cannot interact with this screen due to Android security policies."3. Stale Nodes (Crash Prevention)Problem: An AccessibilityNodeInfo object represents a snapshot in time. If the UI updates (e.g., an animation finishes) and you attempt to call .performAction(CLICK) on an old node, the application will throw an exception or ignore it.Solution: Never cache AccessibilityNodeInfo objects longer than a few milliseconds. Always perform a fresh findAccessibilityNodeInfosBy... search immediately before executing the tap.