SYSTEM 07: SENSORY & CONTEXT SYSTEM (Architecture & Implementation Blueprint)I. Complete Architectural System DiagramThe Sensory & Context System functions as the continuous environmental awareness layer for EUNICE. It monitors hardware sensors, location shifts, battery and power states, user motion, and ambient acoustic levels to construct a real-time situational model of the user's environment.To prevent battery drain, System 07 operates on an Event-Driven & Hardware-Batched Paradigm. It keeps the main application CPU sleeping using hardware co-processor callbacks, waking the processing pipeline only when meaningful context deltas occur.Plaintext                               ┌──────────────────────────────────────────────────────────┐
                               │               HARDWARE SENSOR & OS SIGNALS               │
                               │  [Accelerometer/Gyro] [Fused Location] [Battery/Power]   │
                               │  [Ambient Audio RMS]  [Network State]  [Activity Recog] │
                               └────────────┬─────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 07. SENSORY & CONTEXT SYSTEM                                                                                           │
│                                                                                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. HARDWARE SENSOR BATCHING & EVENT FILTERING                                                                  │   │
│   │    - Hardware FIFO queue processing to prevent continuous CPU wake-locks.                                      │   │
│   │    - Utilizes Significant Motion Detector (SMD) to trigger deep sensor sampling only when motion occurs.      │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
│                                   │                                                                                    │
│                                   ▼                                                                                    │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 2. CONTEXT EXTRACTION & STATE MONITORING                                                                       │   │
│   │                                                                                                                │   │
│   │ ┌──────────────────────┐   ┌──────────────────────┐   ┌──────────────────────┐   ┌───────────────────────────┐ │   │
│   │ │ LOCATION & GEOFENCE  │   │ PHYSICAL ACTIVITY    │   │ AMBIENT AUDIO RMS    │   │ POWER & SYSTEM STATUS     │ │   │
│   │ │ FusedLocationClient  │   │ ActivityRecognition  │   │ Low-power AudioRecord│   │ BatteryManager /          │ │   │
│   │ │ (GPS/Wi-Fi/Cell)     │   │ (Walking/Driving)    │   │ Noise Floor Meter    │   │ PowerManager              │ │   │
│   │ └──────────┬───────────┘   └──────────┬───────────┘   └──────────┬───────────┘   └─────────────┬─────────────┘ │   │
│   └────────────┼──────────────────────────┼──────────────────────────┼─────────────────────────────┼───────────────┘   │
│                └──────────────────────────┼──────────────────────────┴─────────────────────────────┘                   │
│                                           │                                                                            │
│                                           ▼                                                                            │
│   ┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 3. CONTEXT FUSION ENGINE                                                                                       │   │
│   │    - Merges isolated raw signals into a unified situational vector (`UserContext`).                             │   │
│   │    - Calculates state deltas (e.g., transition from `STATIONARY` to `DRIVING_HOME`).                          │   │
│   └───────────────────────────────┬────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────────────────────────┼────────────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Emits ContextUpdate Flow
                                    ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │          SYSTEM 10 (ATTENTION) & SYSTEM 01 (CORE)        │
                               │  Modulates prompt context, notification delivery times,  │
                               │  and voice responses based on current user state.        │
                               └──────────────────────────────────────────────────────────┘
II. Android System Hooks & API MatrixAndroid strictly controls background sensor and location access. System 07 leverages hardware offloading to minimize battery consumption.ComponentAndroid Primary APIRequired System PermissionsPower Optimization StrategyLocation & GeofenceFusedLocationProviderClient / GeofencingClientACCESS_FINE_LOCATION, ACCESS_BACKGROUND_LOCATIONPassive location requests combined with OS-managed hardware geofences (zero CPU polling).Physical ActivityActivityRecognitionClientACTIVITY_RECOGNITIONOffloads activity transition detection (IN_VEHICLE, WALKING, STILL) to the Low-Power Sensor Hub.Motion & GesturesSensorManager (TYPE_SIGNIFICANT_MOTION, TYPE_STEP_DETECTOR)HIGH_SAMPLING_RATE_SENSORSTriggered sensors wake up the AP (Application Processor) only when physical motion thresholds are crossed.Power & System StateBatteryManager / PowerManagerNone (System Broadcasts)Registers receivers for ACTION_POWER_CONNECTED, ACTION_BATTERY_LOW, and isPowerSaveMode.Ambient Audio LevelAudioRecord (Low-power RMS calculation)RECORD_AUDIOSamples a 500ms PCM audio buffer periodically to compute ambient decibel levels without running full STT.III. Core Responsibilities & Mechanics1. Hardware-Offloaded Motion DetectionInstead of constantly listening to high-frequency Accelerometer data ($100\text{ Hz}$ sampling), System 07 registers a TriggerEventListener for Sensor.TYPE_SIGNIFICANT_MOTION. The Android Sensor Hub evaluates raw accelerometer data directly on the low-power DSP chip. The main CPU remains asleep until the user physically picks up or moves the phone.2. Context Fusion State VectorIsolated sensor values are useless to System 01 (Core). System 07 fuses disparate signals into a unified domain model (UserContext). For example:$$\text{GPS = Home} + \text{Activity = Still} + \text{Time = 11 PM} \implies \text{User State: RESTING}$$$$\text{GPS = Highway} + \text{Activity = In Vehicle} + \text{Audio RMS = High} \implies \text{User State: COMMUTING}$$3. Hysteresis & DebouncingTo prevent constant state toggling (e.g., oscillating between WALKING and STILL while standing at a traffic light), System 07 enforces time-window debouncing before committing a context transition state update to System 10 (Attention System).IV. Production Class Architecture (Kotlin)1. Unified Context Domain Models (ContextModels.kt)Kotlinpackage com.eunice.sensory.models

enum class UserActivityState {
    STATIONARY, WALKING, RUNNING, CYCLING, IN_VEHICLE, UNKNOWN
}

enum class PowerEnvironment {
    BATTERY_NORMAL, BATTERY_LOW, CHARGING_AC, CHARGING_WIRELESS
}

data class UserLocationContext(
    val latitude: Double,
    val longitude: Double,
    val accuracyMeters: Float,
    val isKnownLocation: Boolean = false,
    val locationLabel: String? = null // e.g., "Home", "Office"
)

data class UserContextSnapshot(
    val timestampMs: Long = System.currentTimeMillis(),
    val activityState: UserActivityState,
    val location: UserLocationContext?,
    val powerState: PowerEnvironment,
    val ambientNoiseDecibels: Double,
    val isHeadsetConnected: Boolean,
    val isInteractiveScreenOn: Boolean
)
2. Low-Power Sensor Listener (EuniceSensorManager.kt)Leverages trigger sensors to keep the CPU idle.Kotlinpackage com.eunice.sensory.engine

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.hardware.TriggerEvent
import android.hardware.TriggerEventListener
import android.util.Log
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

class EuniceSensorManager(context: Context) {

    private val sensorManager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
    private val significantMotionSensor: Sensor? = sensorManager.getDefaultSensor(Sensor.TYPE_SIGNIFICANT_MOTION)

    private val _isDeviceInMotion = MutableStateFlow(false)
    val isDeviceInMotion: StateFlow<Boolean> = _isDeviceInMotion

    private val motionTriggerListener = object : TriggerEventListener() {
        override fun onTrigger(event: TriggerEvent?) {
            Log.i("EUNICE_SYS07", "Significant Motion Detected by Hardware Sensor Hub.")
            _isDeviceInMotion.value = true
            
            // Re-arm the one-shot trigger sensor
            armSignificantMotionSensor()
        }
    }

    fun armSignificantMotionSensor() {
        significantMotionSensor?.let { sensor ->
            sensorManager.requestTriggerSensor(motionTriggerListener, sensor)
        } ?: Log.w("EUNICE_SYS07", "Significant Motion Sensor not available on this device.")
    }

    fun disarmSensors() {
        significantMotionSensor?.let { sensor ->
            sensorManager.cancelTriggerSensor(motionTriggerListener, sensor)
        }
    }
}
3. Fused Location & Geofencing Engine (EuniceLocationManager.kt)Kotlinpackage com.eunice.sensory.engine

import android.annotation.SuppressLint
import android.content.Context
import android.location.Location
import android.os.Looper
import android.util.Log
import com.google.android.gms.location.*
import com.eunice.sensory.models.UserLocationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

class EuniceLocationManager(private val context: Context) {

    private val fusedLocationClient: FusedLocationProviderClient =
        LocationServices.getFusedLocationProviderClient(context)

    private val _currentLocation = MutableStateFlow<UserLocationContext?>(null)
    val currentLocation: StateFlow<UserLocationContext?> = _currentLocation

    private val locationCallback = object : LocationCallback() {
        override fun onLocationResult(result: LocationResult) {
            val lastLocation: Location = result.lastLocation ?: return
            
            _currentLocation.value = UserLocationContext(
                latitude = lastLocation.latitude,
                longitude = lastLocation.longitude,
                accuracyMeters = lastLocation.accuracy
            )
            Log.i("EUNICE_SYS07", "Location updated: ${lastLocation.latitude}, ${lastLocation.longitude}")
        }
    }

    @SuppressLint("MissingPermission")
    fun startPassiveLocationUpdates() {
        val locationRequest = LocationRequest.Builder(Priority.PRIORITY_BALANCED_POWER_ACCURACY, 300000L) // 5 Min Interval
            .setMinUpdateIntervalMillis(60000L) // 1 Min minimum interval
            .setGranularity(Granularity.GRANULARITY_PERMISSION_LEVEL)
            .build()

        try {
            fusedLocationClient.requestLocationUpdates(
                locationRequest,
                locationCallback,
                Looper.getMainLooper()
            )
        } catch (e: SecurityException) {
            Log.e("EUNICE_SYS07", "Location permissions not granted", e)
        }
    }

    fun stopLocationUpdates() {
        fusedLocationClient.removeLocationUpdates(locationCallback)
    }
}
4. Context Fusion Aggregator (ContextFusionEngine.kt)Merges multi-source telemetry streams into a single thread-safe StateFlow for System 01 and System 10.Kotlinpackage com.eunice.sensory.engine

import android.content.Context
import com.eunice.sensory.models.*
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

class ContextFusionEngine(
    private val context: Context,
    private val sensorManager: EuniceSensorManager,
    private val locationManager: EuniceLocationManager
) {

    private val _userContext = MutableStateFlow(
        UserContextSnapshot(
            activityState = UserActivityState.UNKNOWN,
            location = null,
            powerState = PowerEnvironment.BATTERY_NORMAL,
            ambientNoiseDecibels = 0.0,
            isHeadsetConnected = false,
            isInteractiveScreenOn = true
        )
    )
    val userContext: StateFlow<UserContextSnapshot> = _userContext.asStateFlow()

    fun startFusionPipeline(scope: CoroutineScope) {
        sensorManager.armSignificantMotionSensor()
        locationManager.startPassiveLocationUpdates()

        scope.launch(Dispatchers.Default) {
            combine(
                sensorManager.isDeviceInMotion,
                locationManager.currentLocation
            ) { inMotion, location ->
                
                val derivedActivity = if (inMotion) {
                    UserActivityState.WALKING
                } else {
                    UserActivityState.STATIONARY
                }

                _userContext.value.copy(
                    timestampMs = System.currentTimeMillis(),
                    activityState = derivedActivity,
                    location = location
                )
            }.collect { updatedContext ->
                _userContext.value = updatedContext
            }
        }
    }
}
V. Step-by-Step Implementation Roadmap┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 1: HARDWARE SENSOR HOOKS & BATCHING (Week 1)                                             │
│ - Implement `EuniceSensorManager` using hardware trigger sensors (`TYPE_SIGNIFICANT_MOTION`). │
│ - Validate zero CPU wake-lock overhead when the device remains stationary.                     │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 2: FUSED LOCATION & GEOFENCING (Week 2)                                                  │
│ - Integrate Google Play Services `FusedLocationProviderClient`.                                │
│ - Configure passive background location monitoring and register entry/exit geofences.         │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 3: POWER, NETWORK & AMBIENT AUDIO METRIC SLICING (Week 3)                                │
│ - Implement Android BroadcastReceivers for battery, power line connection, and network state.  │
│ - Build low-power 500ms periodic RMS acoustic noise level calculator via `AudioRecord`.       │
└───────────────────────────────┬────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│ PHASE 4: CONTEXT FUSION ENGINE & DISPATCH (Week 4)                                             │
│ - Construct `ContextFusionEngine` to merge telemetry into a single `UserContextSnapshot`.      │
│ - Bind state emissions to System 10 (Attention System) and System 01 (Core Orchestrator).      │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
VI. Failure Recovery, Edge Cases & Constraints1. Android Background Location Restrictions (API 29+ / API 30+)Problem: Android strictly limits background location requests. If permissions are misconfigured or requested incorrectly, the OS silently drops location updates.Solution: Request ACCESS_FINE_LOCATION first during foreground setup. Only after explicit user approval, prompt for ACCESS_BACKGROUND_LOCATION with clear rationale UI. Fall back to passive location updates provided by other system applications if background location is denied.2. OEM Battery Optimization Aggression (Samsung / Xiaomi / Huawei)Problem: Customized OEM Android ROMs aggressively kill background sensor listeners and coroutine channels to artificially extend battery life.Solution: System 07 must register its background tasks within the persistent Foreground Service declared in System 01. Guide the user to disable OEM battery optimization for EUNICE via Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS.