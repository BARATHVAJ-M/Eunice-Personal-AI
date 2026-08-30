# ENGINE 49: LOCATION ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
The Location Engine provides GPS coordinates and reverse-geocodes them into human-readable addresses (e.g., "123 Main St, New York").

**Working Model:**
- Uses Android `FusedLocationProviderClient` for battery-efficient location gathering.
- Uses `Geocoder` for address translation.

## 2. System Design & Architecture
```mermaid
graph TD
    A[Engine 11 Context / Engine 47 Weather] --> B{Location Engine}
    B --> C[FusedLocationProvider.getLastLocation]
    C -->|Lat/Lon Generated| D[Android Geocoder]
    D --> E[Reverse Geocode to City/Street]
    E --> F[Return Location Context]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 11 (Situation/Context):** Needs location for the system prompt.
- **Engine 47 (Weather):** Needs Lat/Lon for API calls.

**Outputs Sent To:**
- **Engine 01 (LLM):** Formatted text: "Current Location: Seattle, WA".

## 4. Implementation Logic & Code Structure
**Dependencies:** `play-services-location`.

**Core Interfaces (Kotlin):**
```kotlin
class LocationEngine(private val context: Context) {
    private val fusedLocationClient = LocationServices.getFusedLocationProviderClient(context)
    private val geocoder = Geocoder(context, Locale.getDefault())

    @SuppressLint("MissingPermission") // Handled by Engine 12
    suspend fun getCurrentAddress(): String = suspendCoroutine { cont ->
        fusedLocationClient.lastLocation.addOnSuccessListener { location ->
            if (location != null) {
                val addresses = geocoder.getFromLocation(location.latitude, location.longitude, 1)
                val city = addresses?.firstOrNull()?.locality ?: "Unknown City"
                cont.resume(city)
            } else {
                cont.resume("Unknown Location")
            }
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: GPS Disabled**
  - *Trigger:* The user has turned off device location.
  - *Fallback:* `getLastLocation` returns null. The engine silently defaults to returning "Unknown Location" rather than crashing or spamming the user to turn on GPS (unless a specific tool like Navigation absolutely requires it).
