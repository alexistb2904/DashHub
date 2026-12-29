package com.dashhub.companion

import androidx.core.content.ContextCompat
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.PowerManager
import org.json.JSONArray
import org.json.JSONObject

/** App-level cooling only. Never changes the charge circuit or overrides the OEM. */
internal fun batteryThermalLevel(temperatureDeciC: Int?, systemStatus: Int?): Int = maxOf(
    when {
        temperatureDeciC == null -> 0
        temperatureDeciC >= 450 -> 3
        temperatureDeciC >= 400 -> 2
        temperatureDeciC >= 350 -> 1
        else -> 0
    },
    when {
        systemStatus == null -> 0
        systemStatus >= 4 -> 3
        systemStatus >= 3 -> 2
        systemStatus >= 2 -> 1
        else -> 0
    }
)

internal class CoolingPolicy {
    var level = 0
        private set
    private var coolerSince: Long? = null

    /** Escalate immediately. Restore only after two minutes below the previous tier. */
    fun update(temperature: Int?, status: Int?, now: Long): Int {
        val wanted = batteryThermalLevel(temperature, status)
        if (wanted > level) {
            level = wanted
            coolerSince = null
        } else if (wanted < level && (temperature != null || status != null)) {
            val threshold = when (level) { 3 -> 430; 2 -> 380; else -> 330 }
            if (temperature != null && temperature >= threshold) coolerSince = null
            else {
                val since = coolerSince ?: now.also { coolerSince = it }
                if (now - since >= 120_000L) {
                    level = wanted
                    coolerSince = null
                }
            }
        } else coolerSince = null
        return level
    }
}

internal data class BatteryReading(
    val level: Int?,
    val plugged: Boolean?,
    val status: Int?,
    val temperatureDeciC: Int?,
    val voltageMv: Int?,
    val currentUa: Int?,
    val averageCurrentUa: Int?,
    val chargeCounterUah: Int?,
    val health: Int?,
    val cycleCount: Int?,
    val present: Boolean?,
    val thermalStatus: Int?,
) {
    fun json() = JSONObject().apply {
        put("plugged", plugged ?: JSONObject.NULL)
        put("actuallyCharging", status?.let { it == BatteryManager.BATTERY_STATUS_CHARGING } ?: JSONObject.NULL)
        put("status", status ?: JSONObject.NULL)
        put("temperatureDeciC", temperatureDeciC ?: JSONObject.NULL)
        put("voltageMv", voltageMv ?: JSONObject.NULL)
        put("currentUa", currentUa ?: JSONObject.NULL)
        put("averageCurrentUa", averageCurrentUa ?: JSONObject.NULL)
        put("chargeCounterUah", chargeCounterUah ?: JSONObject.NULL)
        put("health", health ?: JSONObject.NULL)
        put("cycleCount", cycleCount ?: JSONObject.NULL)
        put("present", present ?: JSONObject.NULL)
        put("thermalStatus", thermalStatus ?: JSONObject.NULL)
        put("thermalLevel", if (temperatureDeciC == null && thermalStatus == null) JSONObject.NULL else batteryThermalLevel(temperatureDeciC, thermalStatus))
    }
}

/** A five-minute, on-device rolling sample window. Missing/offline time is never invented. */
internal class BatteryHealth private constructor(context: Context) {
    private val app = context.applicationContext
    private val manager = ContextCompat.getSystemService(app, BatteryManager::class.java)
    private val power = ContextCompat.getSystemService(app, PowerManager::class.java)
    private val history = app.getSharedPreferences("dashhub_battery_health", Context.MODE_PRIVATE)
    private val chargeControl = ChargeControlStore(app)
    private var cachedBucket = Long.MIN_VALUE
    private var cachedHistory: JSONObject? = null
    private var cachedLevel: Int? = null
    private var cachedTemperature: Int? = null

    fun read(): BatteryReading {
        val intent = app.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        fun extra(key: String) = intent?.takeIf { it.hasExtra(key) }?.getIntExtra(key, Int.MIN_VALUE)
            ?.takeIf { it != Int.MIN_VALUE }
        fun property(key: Int) = runCatching { manager?.getIntProperty(key) }.getOrNull()
            ?.takeIf { it != Int.MIN_VALUE }
        val present = intent?.takeIf { it.hasExtra(BatteryManager.EXTRA_PRESENT) }
            ?.getBooleanExtra(BatteryManager.EXTRA_PRESENT, true)
        val level = extra(BatteryManager.EXTRA_LEVEL)?.let { n ->
            extra(BatteryManager.EXTRA_SCALE)?.takeIf { it > 0 && n in 0..it }?.let { scale -> (100L * n + scale / 2) / scale }
        }?.toInt() ?: property(BatteryManager.BATTERY_PROPERTY_CAPACITY)?.takeIf { it in 0..100 }
        return BatteryReading(
            level = level.takeUnless { present == false },
            plugged = extra(BatteryManager.EXTRA_PLUGGED)?.let { it != 0 },
            status = extra(BatteryManager.EXTRA_STATUS)?.takeIf { it in 2..5 && present != false },
            temperatureDeciC = extra(BatteryManager.EXTRA_TEMPERATURE)?.takeIf { it in -400..1000 && present != false },
            voltageMv = extra(BatteryManager.EXTRA_VOLTAGE)?.takeIf { it in 1..20000 && present != false },
            currentUa = property(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW)?.takeIf { present != false },
            averageCurrentUa = property(BatteryManager.BATTERY_PROPERTY_CURRENT_AVERAGE)?.takeIf { present != false },
            chargeCounterUah = property(BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER)?.takeIf { it >= 0 && present != false },
            health = extra(BatteryManager.EXTRA_HEALTH)?.takeIf { it > 1 && present != false },
            cycleCount = if (Build.VERSION.SDK_INT >= 34) extra(BatteryManager.EXTRA_CYCLE_COUNT)?.takeIf { it > 0 && present != false } else null,
            present = present,
            thermalStatus = if (Build.VERSION.SDK_INT >= 29) runCatching { power?.currentThermalStatus }.getOrNull() else null,
        )
    }

    private fun samples(): List<JSONObject> = runCatching {
        val array = JSONArray(history.getString("samples", "[]"))
        List(array.length()) { array.getJSONObject(it) }
    }.getOrDefault(emptyList())

    @Synchronized
    fun observe(reading: BatteryReading, now: Long = System.currentTimeMillis()): JSONObject {
        val bucket = now / 300_000L
        val level = reading.level.takeUnless { reading.present == false }
        val temperature = reading.temperatureDeciC.takeUnless { reading.present == false }
        if (cachedBucket == bucket && (level == null || cachedLevel != null) &&
            (temperature == null || cachedTemperature?.let { it >= temperature } == true)) {
            cachedHistory?.let { return it }
        }
        val recent = samples().filter { it.optLong("slot", -1) in (bucket - 287)..bucket }.toMutableList()
        val sample = recent.firstOrNull { it.optLong("slot") == bucket }
        val previousLevel = sample?.optInt("level", -1)?.takeIf { it in 0..100 }
        val previousTemperature = sample?.optInt("temp", Int.MIN_VALUE)?.takeIf { it in -400..1000 }
        val sampledLevel = previousLevel ?: level
        val maxTemperature = listOfNotNull(previousTemperature, temperature).maxOrNull()
        if (sampledLevel != previousLevel || maxTemperature != previousTemperature) {
            val current = sample ?: JSONObject().put("slot", bucket).also { recent.add(it) }
            current.put("level", sampledLevel ?: JSONObject.NULL).put("temp", maxTemperature ?: JSONObject.NULL)
            history.edit().putString("samples", JSONArray(recent).toString()).apply()
        }
        val levels = recent.mapNotNull { it.optInt("level", -1).takeIf { v -> v in 0..100 } }
        val temps = recent.mapNotNull { it.optInt("temp", Int.MIN_VALUE).takeIf { v -> v in -400..1000 } }
        val hours = JSONArray()
        for (h in 23 downTo 0) {
            val max = recent.filter { (bucket - it.optLong("slot")) / 12 == h.toLong() }
                .mapNotNull { it.optInt("temp", Int.MIN_VALUE).takeIf { v -> v in -400..1000 } }.maxOrNull()
            hours.put(max ?: JSONObject.NULL)
        }
        return JSONObject().apply {
            put("levelSamples", levels.size)
            put("above80Samples", levels.count { it > 80 })
            put("above90Samples", levels.count { it > 90 })
            put("above95Samples", levels.count { it > 95 })
            put("temperatureSamples", temps.size)
            put("hotSamples", temps.count { it >= 400 })
            put("maxTemperatureDeciC", temps.maxOrNull() ?: JSONObject.NULL)
            put("hourlyMaxDeciC", hours)
        }.also {
            cachedBucket = bucket
            cachedLevel = sampledLevel
            cachedTemperature = maxTemperature
            cachedHistory = it
        }
    }

    fun snapshot(reading: BatteryReading): JSONObject =
        reading.json().put("history", observe(reading)).put("externalControl", chargeControl.telemetry())

    companion object {
        private var instance: BatteryHealth? = null
        @Synchronized
        fun get(context: Context): BatteryHealth =
            instance ?: BatteryHealth(context).also { instance = it }
    }
}

/** API 29-only type isolated so Android 8/9 never instantiate it. */
@androidx.annotation.RequiresApi(29)
internal class SystemThermalObserver(context: Context, onChange: () -> Unit) {
    private val manager = ContextCompat.getSystemService(context, PowerManager::class.java)
    private val listener = PowerManager.OnThermalStatusChangedListener { onChange() }
    fun start() { manager?.addThermalStatusListener(listener) }
    fun stop() { manager?.removeThermalStatusListener(listener) }
}

internal fun chargeGuide(manufacturer: String): String = when (manufacturer.lowercase(java.util.Locale.ROOT)) {
    "samsung" -> "samsung"
    "google" -> "google"
    "lenovo" -> "lenovo"
    "asus" -> "asus"
    "sony" -> "sony"
    "oneplus", "oppo", "realme", "xiaomi", "redmi", "poco", "nothing", "honor", "huawei", "motorola" -> "other_oem"
    else -> "generic"
}
