# ENGINE 34: BROWSER ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Browser Engine allows EUNICE to quickly fetch raw text from a URL. Unlike the advanced "Web Research Agent" which conducts multi-step Google searches, this is a simple, deterministic HTTP fetcher designed to read a specific webpage and strip the HTML.

**Working Model:**
- Stateless, runs in a coroutine.
- Uses standard HTTP clients (e.g., OkHttp).
- Applies basic DOM parsing (e.g., Jsoup) to remove ads, scripts, and CSS, returning only the main `<p>` text.

## 2. System Design & Architecture
```mermaid
graph LR
    A[URL Provided] --> B[OkHttp GET Request]
    B --> C{HTTP 200?}
    C -->|Yes| D[Jsoup DOM Parser]
    D --> E[Strip Scripts/Nav/Footer]
    E --> F[Raw Markdown/Text String]
    C -->|No| G[Return Error to LLM]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM) or Agents:** Passes a specific URL to read.

**Outputs Sent To:**
- **Engine 01 (LLM):** Feeds the scraped text back into the LLM context so it can summarize the article for the user.

## 4. Implementation Logic & Code Structure
**Dependencies:** `OkHttp3`, `Jsoup`.

**Core Interfaces (Kotlin):**
```kotlin
class BrowserEngine {
    private val client = OkHttpClient()

    suspend fun fetchArticleText(url: String): String = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(url).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) return@use "Error: HTTP ${response.code}"
            
            val html = response.body?.string() ?: return@use "Error: Empty body"
            
            // Jsoup cleans the DOM to save massive amounts of LLM tokens
            val document = Jsoup.parse(html)
            return@use document.body().text()
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: JavaScript-Heavy Sites / Cloudflare**
  - *Trigger:* Site uses React/Angular (empty HTML body) or blocks bots with a Cloudflare captcha.
  - *Fallback:* The Browser Engine detects an abnormally short body length or a 403 Forbidden. It returns: "Failed to read site due to anti-bot protection." The LLM is instructed to abandon the URL and try finding the information on a different site.
