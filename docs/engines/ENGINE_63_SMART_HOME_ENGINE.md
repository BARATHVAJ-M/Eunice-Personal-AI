# ENGINE 63: SMART HOME ENGINE (Implementation Blueprint)

## 1. Core Purpose & Working Model
Allows EUNICE to control IoT devices (lights, thermostats) on the local network without relying on cloud bridges (like Alexa or Google Home), ensuring speed and privacy.

**Working Model:**
- Sends direct HTTP/CoAP requests to local IP addresses (e.g., Philips Hue Bridge, Home Assistant local instance).

## 2. System Design & Architecture
```mermaid
graph LR
    A[Intent: 'Turn off lights'] --> B[Smart Home Engine]
    B --> C[Lookup Local IP for 'Lights']
    C --> D[Send HTTP PUT to 192.168.1.100]
    D --> E[Lights Turn Off]
```

## 3. Connections & Inter-Process Communication (IPC)
**Inputs Received From:**
- **Engine 06 (Intent Router):** Fast Tier 1 execution.

**Outputs Sent To:**
- **Local Network Devices.**

## 4. Implementation Logic & Code Structure
**Dependencies:** OkHttp.

**Core Interfaces (Kotlin):**
```kotlin
class SmartHomeEngine {
    
    // Requires configuration of device IPs via UI settings
    private val deviceMap = mapOf("bedroom lights" to "192.168.1.55/api/turn_off")

    suspend fun toggleDevice(deviceName: String, state: Boolean): Boolean {
        val url = deviceMap[deviceName.lowercase()] ?: return false
        
        // Execute fast local HTTP request
        val client = OkHttpClient()
        val request = Request.Builder().url("http://$url").build()
        
        return try {
            client.newCall(request).execute().isSuccessful
        } catch (e: Exception) {
            false
        }
    }
}
```

## 5. Failure Cases & Fallbacks
- **NON-CRITICAL: Not on Home Wi-Fi**
  - *Trigger:* User is at work and says "Turn off my bedroom lights".
  - *Fallback:* The HTTP request fails because the local IP is unreachable. The engine intercepts the `ConnectException` and routes the command to the Cloud Fallback Engine (56) to attempt sending the command via the Home Assistant Cloud API.
