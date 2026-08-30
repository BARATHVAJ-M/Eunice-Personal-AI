SYSTEM 09: WEB SEARCH, SCRAPING & MEDIA INTELLIGENCE SYSTEM (Architecture & Implementation Blueprint)
I. Complete Architectural System Diagram

The Web Search, Scraping & Media Intelligence System provides EUNICE with live external internet awareness, designed entirely around the **Ultra Low Memory** philosophy. Instead of loading heavy HTML parsers (like Jsoup) or massive background rendering engines (like WebView), EUNICE delegates heavy lifting to the Android OS and native browser.

System 09 operates strictly as a lightweight coordinator.

                               ┌──────────────────────────────────────────────────────────┐
                               │                REQUEST FROM SYSTEM 01 (CORE)             │
                               │  [Web Search Query] https://www.imdb.com/title/tt8936646/│
                               └────────────┬─────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 09. WEB SEARCH, SCRAPING & MEDIA INTELLIGENCE SYSTEM                                                                  │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. ROUTER & STRATEGY SELECTOR                                                                                  │   │
│   │    - Analyzes target URL/Query. Decides between Background Socket vs Foreground Browser Delegation.            │   │
│   └───────────────────────────────┬───────────────────────────────────────────────┬────────────────────────────────┘   │
│                                   │                                               │                                    │
│         ┌─────────────────────────┴─────────────────────────┐   ┌─────────────────┴────────────────────────────────┐   │
│         ▼ [FAST PATH: BACKGROUND EXTRACTION]                │   │ ▼ [DEEP PATH: BROWSER DELEGATION]                │   │
│ ┌───────────────────────────────────────────────────┐       │   │ ┌──────────────────────────────────────────────┐ │   │
│ │ Native HttpURLConnection                          │       │   │ │ Native Android Browser (Chrome)              │ │   │
│ │ - Direct socket GET requests for raw text.        │       │   │ │ - EUNICE fires ACTION_VIEW Intent.           │ │   │
│ │ - Blind Regex tags stripping. Zero dependencies.  │       │   │ │ - Chrome renders heavy React/JS/CSS.         │ │   │
│ │ - Ultra-low memory overhead (kb).                 │       │   │ │ - System 02 (Accessibility) reads the screen.│ │   │
│ └─────────────────────────┬─────────────────────────┘       │   │ └──────────────────────┬───────────────────────┘ │   │
│                           │                                 │   │                        │                         │   │
│                           └─────────────────────────┬───────┴────────────────────────┘                         │   │
│                                                     │                                                                  │
│                                                     ▼                                                                  │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. PAYLOAD BOUNDING & ROUTING                                                                                  │   │
│   │    - Truncates raw text/screen nodes to 4000 characters to protect LLM RAM limits.                             │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Returns Clean Structured Payload (Markdown / JSON)
                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │           SYSTEM 01 (CORE) & SYSTEM 08 (MEMORY)          │
                               │  Processes extracted page content to answer user query   │
                               └──────────────────────────────────────────────────────────┘

II. Android System Hooks & API Matrix
Component	Technology / Framework	Required Permissions	Execution Strategy
Static Scraping	java.net.HttpURLConnection	INTERNET, ACCESS_NETWORK_STATE	Direct HTTP socket connections. Uses Regex to strip HTML. No heavy parsing libraries.
Dynamic Scraping	Android Intent (ACTION_VIEW) & AccessibilityNodeInfo	INTERNET, ACCESSIBILITY	Passes the URL to the default browser. Once loaded, EUNICE uses accessibility nodes to read the rendered text directly off the screen, bypassing the need to render JS locally.

III. Core Responsibilities & Mechanics

1. Ultra-Low Memory Architecture
EUNICE must never instantiate an Android `WebView` locally for scraping. WebViews consume ~100MB+ of RAM just to initialize the Chromium engine.
Instead:
- **Background Extract:** Use basic `HttpURLConnection` to grab raw text, stripping HTML with naive Regex.
- **Foreground Render:** If a site is JavaScript-heavy and fails the background extract, EUNICE opens Chrome, lets Chrome take the RAM hit, and simply reads the screen via Android Accessibility APIs.

2. Payload Size Management
Scraping massive pages can flood System 01's LLM context window and crash the phone.
System 09 rigidly truncates extracted content to a maximum threshold of 4000 characters (~1000 tokens) before passing it to System 01.

IV. Production Class Architecture (Kotlin)

1. Search Result Models (WebModels.kt)
```kotlin
package com.eunice.web.models

data class ExtractedWebContent(
    val url: String,
    val title: String,
    val textContent: String,
    val timestampMs: Long = System.currentTimeMillis()
)
```

2. Ultra-Light Background Scraper (WebResearchScraper.kt)
```kotlin
package com.eunice.research

import java.net.HttpURLConnection
import java.net.URL

class WebResearchScraper {
    suspend fun fetchUrlText(urlString: String): ExtractedWebContent? {
        // Simple socket connection. No Jsoup.
        val conn = URL(urlString).openConnection() as HttpURLConnection
        val html = conn.inputStream.bufferedReader().use { it.readText() }
        
        // Blind regex strip to save memory
        var clean = html.replace(Regex("<[^>]+>"), " ").replace(Regex("\\s+"), " ")
        return ExtractedWebContent(urlString, "Web Page", clean.take(4000))
    }
}
```
3. Foreground Browser Delegation (WebIntelligenceEngine.kt & System 02 Hook)
When a page requires JS rendering or login credentials, EUNICE opens Chrome via an Android Intent:

```kotlin
package com.eunice.research

import android.content.Context
import android.content.Intent
import android.net.Uri

class WebIntelligenceEngine(private val context: Context) {
    fun delegateToBrowser(urlString: String) {
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(urlString)).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            setPackage("com.android.chrome") // Target Chrome specifically
        }
        context.startActivity(intent)
        // System 02 Accessibility Node Scanner will take over to read the screen
    }
}
```

V. Step-by-Step Implementation Roadmap
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: HTTP CLIENT BACKGROUND EXTRACTION (Week 1)                                            │
│ - Implement `WebResearchScraper` using native Java Sockets.                                    │
│ - Implement zero-dependency Regex HTML stripper.                                               │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: BROWSER DELEGATION PIPELINE (Week 2)                                                  │
│ - Connect `WebIntelligenceEngine` to Android Intent System (`ACTION_VIEW`).                    │
│ - Build System 02 hook to extract text from Chrome's `AccessibilityNodeInfo` tree.             │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: ORCHESTRATION & ROUTING (Week 3)                                                      │
│ - Route all scraping requests. Try background HTTP first. If it returns sparse text (SPAs),    │
│   fire the foreground intent and scrape the screen.                                            │
└───────────────────────────────┴────────────────────────────────────────────────────────────────┘

VI. Failure Recovery, Edge Cases & Constraints
1. Anti-Bot / Cloudflare Captcha Blocks
Problem: Web servers protected by Cloudflare return HTTP 403 or Captchas when accessed by background sockets.
Solution: The background socket fails. EUNICE seamlessly falls back to Browser Delegation. Chrome opens on the screen. Because Chrome is a real browser (and often has user cookies), Cloudflare passes it immediately. System 02 then reads the article off the screen.

2. Foreground Interruption
Problem: Scraping a complex React site requires popping Chrome open over whatever the user is currently doing.
Solution: As requested by the ultra-low memory philosophy, this is an accepted constraint. Hardware resources are protected at the cost of slight screen interruption. EUNICE can use the Accessibility API to press the "Home" or "Back" button automatically once it has finished reading the screen.
Problem: Web servers protected by Cloudflare or Akamai return HTTP 403 or interactive Captchas when accessed by standard scraping scripts.

Solution: When HTTP 403 or 503 status codes are encountered, System 09 aborts scraping immediately and returns a structured error to System 01: "ACCESS_RESTRICTED_BY_HOST". System 01 then falls back to alternative search result URLs rather than retrying the blocked site repeatedly.

3. Payload Size Management
Problem: Scraping massive pages (e.g., long documentation or multi-megabyte HTML tables) can flood System 01's LLM context window.

Solution: System 09 truncates extracted markdown content to a maximum threshold of 4000 characters (~1000 tokens) before passing it to System 01. Complete unabridged contents are stored in System 08 (Knowledge & Memory) for chunked retrieval.