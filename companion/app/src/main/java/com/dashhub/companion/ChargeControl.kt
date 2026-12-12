package com.dashhub.companion

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL

/** No host names, redirects, public addresses or arbitrary HTTP actions. */
internal fun privatePlugAddress(raw: String): String? {
    val parts = raw.trim().split('.')
    if (parts.size != 4 || parts.any { it.isEmpty() || it.length > 3 || it.any { c -> c !in '0'..'9' } }) return null
    val values = parts.map { it.toIntOrNull()?.takeIf { n -> n in 0..255 } ?: return null }
    val isPrivate = values[0] == 10 || (values[0] == 172 && values[1] in 16..31) ||
        (values[0] == 192 && values[1] == 168)
    return if (isPrivate && values.last() in 1..254) values.joinToString(".") else null
}

internal fun validChargeWindow(low: Int, high: Int) = low in 35..60 && high in 60..85 && high - low >= 15

internal data class ChargeConfig(val address: String, val deviceId: String, val low: Int, val high: Int)

internal class ChargeControlStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("dashhub_charge_control", Context.MODE_PRIVATE)
    fun read(): ChargeConfig? {
        val address = privatePlugAddress(prefs.getString("address", "").orEmpty()) ?: return null
        val id = prefs.getString("deviceId", "").orEmpty()
        val low = prefs.getInt("low", 40)
        val high = prefs.getInt("high", 70)
        return ChargeConfig(address, id, low, high).takeIf { id.isNotBlank() && validChargeWindow(low, high) }
    }
    fun save(config: ChargeConfig) {
        prefs.edit().putString("address", config.address).putString("deviceId", config.deviceId)
            .putInt("low", config.low).putInt("high", config.high)
            .putString("status", "waiting").putLong("updated", 0).apply()
    }
    fun clear() { prefs.edit().clear().apply() }
    fun report(config: ChargeConfig, status: String) {
        if (read() == config) prefs.edit().putString("status", status).putLong("updated", System.currentTimeMillis()).apply()
    }
    fun telemetry(): JSONObject {
        val config = read() ?: return JSONObject().put("mode", "monitor")
        val fresh = System.currentTimeMillis() - prefs.getLong("updated", 0) in 0L..120_000L
        return JSONObject().put("mode", "shelly").put("low", config.low).put("high", config.high)
            .put("status", if (fresh) prefs.getString("status", "waiting") else "waiting")
    }
}

internal interface ChargeController {
    fun tick(reading: BatteryReading)
    fun stop()
}

/** Official Shelly Gen2+ JSON RPC, deliberately limited to dedicated consumer plugs.
 * The controller never changes plug configuration and refuses to cut power unless
 * independent auto-on and power-on-after-reboot are already configured.
 */
internal class ShellyRpc(private val address: String) {
    init { require(privatePlugAddress(address) == address) }
    private fun call(method: String, params: JSONObject = JSONObject()): JSONObject {
        val connection = URL("http://" + address + "/rpc").openConnection(Proxy.NO_PROXY) as HttpURLConnection
        try {
            connection.requestMethod = "POST"
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 1500
            connection.readTimeout = 1500
            connection.doOutput = true
            connection.useCaches = false
            connection.setRequestProperty("Content-Type", "application/json")
            val body = JSONObject().put("id", 1).put("method", method).put("params", params).toString().toByteArray(Charsets.UTF_8)
            connection.setFixedLengthStreamingMode(body.size)
            connection.outputStream.use { it.write(body) }
            check(connection.responseCode == 200)
            val reply = connection.inputStream.reader(Charsets.UTF_8).use {
                val buffer = CharArray(16385)
                var end = 0
                while (end < buffer.size) {
                    val count = it.read(buffer, end, buffer.size - end)
                    if (count < 0) break
                    end += count
                }
                check(end < buffer.size)
                JSONObject(String(buffer, 0, end))
            }
            check(!reply.has("error"))
            return reply.getJSONObject("result")
        } finally { connection.disconnect() }
    }
    private fun component() = JSONObject().put("id", 0)
    fun identity(): String {
        val info = call("Shelly.GetDeviceInfo")
        val id = info.optString("id")
        check(info.optInt("gen") >= 2 && !info.optBoolean("auth_en", true))
        check(id.startsWith("shelly", ignoreCase = true) && id.contains("plug", ignoreCase = true) && id.length <= 100)
        return id
    }
    fun failSafeSeconds(): Int {
        val config = call("Switch.GetConfig", component())
        val delay = config.optDouble("auto_on_delay", Double.NaN)
        check(config.optBoolean("auto_on") && config.has("auto_off") && !config.optBoolean("auto_off") &&
            config.optString("initial_state") == "on" && delay.isFinite() && delay in 60.0..3600.0)
        return minOf(delay.toInt(), 1800)
    }
    fun status() = call("Switch.GetStatus", component())
    fun set(on: Boolean, timer: Int? = null) {
        val params = component().put("on", on)
        if (timer != null) params.put("toggle_after", timer)
        call("Switch.Set", params)
    }
    companion object {
        fun validate(address: String, low: Int, high: Int): ChargeConfig {
            require(validChargeWindow(low, high))
            val rpc = ShellyRpc(address)
            val id = rpc.identity()
            rpc.failSafeSeconds()
            check(rpc.status().optBoolean("output"))
            return ChargeConfig(address, id, low, high)
        }
    }
}

/** Foreground-only and optional. A failed or timed-out cut never starts another cut
 * until a new low-threshold observation. The outlet's hardware timer is the final fallback.
 * Calls are serialized on a dedicated worker, never on the UI thread. */
internal class ShellyChargeController(private val store: ChargeControlStore) : ChargeController {
    @Volatile var running = false
    private var config: ChargeConfig? = null
    private var ownedCut: ChargeConfig? = null
    private var armed = true

    private fun restore() {
        val owned = ownedCut ?: return
        val ok = runCatching {
            val rpc = ShellyRpc(owned.address)
            check(rpc.identity() == owned.deviceId)
            if (!rpc.status().getBoolean("output")) {
                rpc.set(true)
                check(rpc.status().getBoolean("output"))
            }
        }.isSuccess
        if (ok) ownedCut = null
        store.report(owned, if (ok) "charging" else "failsafe")
    }

    override fun stop() { restore() }

    override fun tick(reading: BatteryReading) {
        val selected = store.read()
        if (selected != config) {
            restore()
            if (ownedCut != null) return
            config = selected
            armed = true
        }
        val current = selected ?: return
        if (!running) { restore(); return }
        val level = reading.level
        if (level == null || reading.present == false || reading.plugged == null ||
            (reading.temperatureDeciC == null && reading.thermalStatus == null) ||
            batteryThermalLevel(reading.temperatureDeciC, reading.thermalStatus) >= 2) {
            restore()
            store.report(current, "waiting")
            return
        }
        if (level <= current.low) armed = true
        try {
            val rpc = ShellyRpc(current.address)
            check(rpc.identity() == current.deviceId)
            val status = rpc.status()
            check(status.has("output"))
            val output = status.getBoolean("output")
            if (ownedCut != null) {
                if (output) {
                    ownedCut = null
                    // A hardware timeout or manual override restored power. Do not fight it.
                    store.report(current, if (armed) "charging" else "failsafe")
                    return
                }
                if (level <= current.low || !running) restore()
                else store.report(current, "holding")
                return
            }
            if (!output) { store.report(current, "waiting"); return } // never override someone else's off state
            if (armed && level >= current.high && reading.plugged == true && running) {
                val timer = rpc.failSafeSeconds()
                if (!running) return
                // Mark before sending: even an ambiguous network failure may have cut power.
                ownedCut = current
                armed = false
                rpc.set(false, timer)
                val result = rpc.status()
                check(result.has("output") && !result.getBoolean("output") &&
                    result.optDouble("timer_duration", 0.0) in 1.0..3600.0)
                if (!running) restore()
                else store.report(current, "holding")
            } else store.report(current, if (armed) "charging" else "failsafe")
        } catch (_: Exception) {
            restore()
            store.report(current, "unavailable")
        }
    }
}
