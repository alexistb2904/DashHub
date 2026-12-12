package com.dashhub.companion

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
internal class BatteryHealth(context: Context) {
    private val app = context.applicationContext
    private val manager = app.getSystemService(BatteryManager::class.java)
    private val power = app.getSystemService(PowerManager::class.java)
    private val history = app.getSharedPreferences("dashhub_battery_health", Context.MODE_PRIVATE)
    private var cachedBucket = Long.MIN_VALUE
    private var cachedHistory: JSONObject? = null

    fun read(): BatteryReading {
        val intent = app.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        fun extra(key: String) = intent?.takeIf { it.hasExtra(key) }?.getIntExtra(key, Int.MIN_VALUE)
            ?.takeIf { it != Int.MIN_VALUE }
        fun property(key: Int) = runCatching { manager?.getIntProperty(key) }.getOrNull()
            ?.takeIf { it != Int.MIN_VALUE }
        val present = intent?.takeIf { it.hasExtra(BatteryManager.EXTRA_PRESENT) }
            ?.getBooleanExtra(BatteryManager.EXTRA_PRESENT, true)
        val level = property(BatteryManager.BATTERY_PROPERTY_CAPACITY)?.takeIf { it in 0..100 }
            ?: extra(BatteryManager.EXTRA_LEVEL)?.let { n ->
                extra(BatteryManager.EXTRA_SCALE)?.takeIf { it > 0 }?.let { scale -> (100L * n / scale).toInt().takeIf { it in 0..100 } }
            }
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

    fun observe(reading: BatteryReading, now: Long = System.currentTimeMillis()): JSONObject {
        val bucket = now / 300_000L
        if (cachedBucket == bucket) cachedHistory?.let { return it }
        val old = samples()
        val recent = old.filter { it.optLong("slot", -1) in (bucket - 287)..bucket }.toMutableList()
        if (recent.none { it.optLong("slot") == bucket } && reading.present != false &&
            (reading.level != null || reading.temperatureDeciC != null)) {
            recent.add(JSONObject().put("slot", bucket)
                .put("level", reading.level ?: JSONObject.NULL)
                .put("temp", reading.temperatureDeciC ?: JSONObject.NULL))
            history.edit().putString("samples", JSONArray(recent).toString()).apply()
        }
        val levels = recent.mapNotNull { it.optInt("level", -1).takeIf { v -> v in 0..100 } }
        val temps = recent.mapNotNull { it.optInt("temp", Int.MIN_VALUE).takeIf { v -> v in -400..1000 } }
        val hours = JSONArray()
        for (h in 23 downTo 0) {
            val max = recent.filter { it.optLong("slot") / 12 == bucket / 12 - h }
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
        }.also { cachedBucket = bucket; cachedHistory = it }
    }

    fun snapshot(): JSONObject {
        val reading = read()
        return reading.json().put("history", observe(reading)).put("externalControl", ChargeControlStore(app).telemetry())
    }
}

/** API 29-only type isolated so Android 8/9 never instantiate it. */
@androidx.annotation.RequiresApi(29)
internal class SystemThermalObserver(context: Context, onChange: () -> Unit) {
    private val manager = context.getSystemService(PowerManager::class.java)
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
