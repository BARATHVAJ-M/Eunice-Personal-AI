# ENGINE 47: WEATHER ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Weather Engine fetches current meteorological data and forecasts. 

**Working Model:**
- API-driven (Tier 2).
- Caches results for 30 minutes to prevent API spam and save battery.

## 2. System Design & Architecture
```mermaid
graph TD
    A[User asks 'Weather?'] --> B{Weather Engine}
    B --> C{Check Cache}
    C -->|Under 30 mins| D[Return Cached JSON]
    C -->|Expired| E[Call Engine 49 Location Engine]
    E --> F[Fetch Lat/Lon]
    F --> G[Call OpenMeteo / WeatherAPI]
    G --> H[Update Cache & Return]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 01 (LLM) or System 10 (Proactive Morning Briefing).**

**Outputs Sent To:**
- **Engine 01 (LLM):** Injects a clean JSON string of weather data for the LLM to format naturally.

## 4. Implementation Logic & Code Structure
**Dependencies:** Retrofit / OkHttp.

**Core Interfaces (Kotlin):**
```kotlin
class WeatherEngine(private val locationEngine: LocationEngine) {
    
    private var cachedWeather: String? = null
    private var lastFetchTime = 0L

    suspend fun getWeather(): String {
        if (System.currentTimeMillis() - lastFetchTime < 30 * 60 * 1000 && cachedWeather != null) {
            return cachedWeather!!
        }

        val location = locationEngine.getLastKnownLocation()
        // Make HTTP Request to free OpenMeteo API
        val response = fetchFromApi(location.lat, location.lon)
        
        cachedWeather = response
        lastFetchTime = System.currentTimeMillis()
        
        return response
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: API Down / No Internet**
  - *Trigger:* The HTTP request times out.
  - *Fallback:* Returns the last cached value and appends a warning to the LLM context: "(Note: This weather data is X hours old due to network failure)."
