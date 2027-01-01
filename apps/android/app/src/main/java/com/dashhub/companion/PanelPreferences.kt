package com.dashhub.companion

import android.content.Context
import org.json.JSONObject

internal class PanelPreferences(context: Context) {
    private val store = context.getSharedPreferences("dashhub_panel", Context.MODE_PRIVATE)

    fun read(): JSONObject = sanitize(
        runCatching { JSONObject(store.getString("settings", "{}") ?: "{}") }.getOrDefault(JSONObject())
    )

    fun save(settings: JSONObject): Boolean {
        val address = settings.optString("address")
        if (address.isNotEmpty() && lanScreenUrl(address) == null) return false
        return store.edit().putString("settings", sanitize(settings).toString()).commit()
    }

    fun hasSettings() = store.contains("settings")
    fun usageMode() = UsageMode.fromKey(store.getString("usageMode", null))
    fun suggestHome() = store.getBoolean("suggestHome", false)
    fun dismissHome() { store.edit().remove("suggestHome").apply() }

    fun applyMode(mode: UsageMode): Boolean {
        val next = read().apply {
            put("awake", mode.awake)
            put("idleMinutes", mode.idleMinutes)
            put("autoOpen", mode.autoOpen)
            put("dimOffline", mode == UsageMode.DEDICATED)
            put("idleStyle", "black")
            put("sleepOffline", mode == UsageMode.DEDICATED)
            if (mode == UsageMode.DEDICATED) {
                put("activeBrightness", 40)
                put("idleBrightness", 2)
                put("thermalProtection", true)
            }
        }
        // Keep the connection, pairing and any existing Android Home role.
        return store.edit().putString("usageMode", mode.key)
            .putBoolean("suggestHome", mode == UsageMode.DEDICATED)
            .putString("settings", sanitize(next).toString()).commit()
    }

    fun session(): CompanionSession? {
        val origin = store.getString("origin", null)?.let(::lanScreenUrl) ?: return null
        val id = store.getString("id", null) ?: return null
        val token = store.getString("token", null) ?: return null
        return CompanionSession(origin, id, token)
    }

    fun pair(session: CompanionSession): Boolean {
        val settings = read().put("address", session.origin)
        return store.edit().putString("origin", session.origin).putString("id", session.id)
            .putString("token", session.token).remove("bluetoothPc").remove("ack").remove("lastAction").remove("lastActionResult")
            .putString("settings", sanitize(settings).toString()).commit()
    }

    /** The paired PC answers at another address: the pairing stays the same. */
    fun move(session: CompanionSession, origin: String): Boolean {
        val current = session() ?: return false
        if (current.id != session.id || current.token != session.token || lanScreenUrl(origin) == null) return false
        return store.edit().putString("origin", origin)
            .putString("settings", sanitize(read().put("address", origin)).toString()).commit()
    }

    /** The radio of the paired PC, unless this device was told not to use it. */
    fun bluetoothPc(): String? = store.getString("bluetoothPc", null)?.takeIf { bluetoothOn() }
    fun knowsBluetooth() = store.contains("bluetoothPc")
    fun bluetoothOn() = store.getBoolean("bluetoothOn", true)
    fun setBluetoothOn(on: Boolean) { store.edit().putBoolean("bluetoothOn", on).apply() }
    fun saveBluetoothPc(address: String) { store.edit().putString("bluetoothPc", address).putBoolean("bluetoothOn", true).apply() }

    /** At each check-in the PC says where its Bluetooth is, or nothing once its owner turned that connection off. */
    fun learnBluetooth(response: JSONObject) {
        if (!response.has("bluetooth")) return
        val address = response.optString("bluetooth")
        if (address == store.getString("bluetoothPc", "")) return
        if (address.matches(Regex("([0-9A-F]{2}:){5}[0-9A-F]{2}"))) store.edit().putString("bluetoothPc", address).apply()
        else store.edit().remove("bluetoothPc").apply()
    }

    fun forget() {
        store.edit().remove("bluetoothPc").remove("bluetoothOn").remove("origin").remove("id").remove("token").remove("ack").remove("lastAction").remove("lastActionResult").apply()
    }

    fun ack(): Long = store.getLong("ack", -1L)
    fun acknowledge(revision: Long) { store.edit().putLong("ack", revision).apply() }

    fun lastAction(): PanelActionAck? {
        val id = store.getString("lastAction", null) ?: return null
        val result = store.getString("lastActionResult", null) ?: return null
        return PanelActionAck(id, result)
    }

    fun recordAction(action: PanelActionAck) {
        store.edit().putString("lastAction", action.id).putString("lastActionResult", action.result).commit()
    }

    fun displaySettings(source: JSONObject): JSONObject = sanitize(source).apply {
        remove("address")
        remove("zoom")
        remove("graphics")
    }

    fun adopt(prefs: JSONObject, response: JSONObject, revision: Long): JSONObject? {
        val remote = response.optJSONObject("settings") ?: return null
        if (response.optLong("revision", -1L) == revision) return null
        return remoteSettings(prefs, remote).takeIf(::save)
    }

    fun remoteSettings(current: JSONObject, changed: JSONObject): JSONObject {
        val next = JSONObject(current.toString())
        for (key in displaySettings(current).keys()) {
            if (changed.has(key) && !changed.isNull(key)) next.put(key, changed.get(key))
        }
        return sanitize(next)
    }

    private fun sanitize(value: JSONObject) = JSONObject().apply {
        put("address", lanScreenUrl(value.optString("address")) ?: "")
        put("autoOpen", value.optBoolean("autoOpen", true))
        put("fullScreen", value.optBoolean("fullScreen", true))
        put("awake", value.optString("awake").takeIf { it in setOf("system", "charging", "always") } ?: if (value.optString("awake") == "never") "system" else "charging")
        put("idleMinutes", value.optInt("idleMinutes", 3).coerceIn(0, 60))
        put("activeBrightness", value.optInt("activeBrightness", 65).coerceIn(5, 100))
        put("idleBrightness", value.optInt("idleBrightness", 4).coerceIn(1, 20))
        put("idleStyle", idleStyle(value.optString("idleStyle")))
        put("dimOffline", value.optBoolean("dimOffline", true))
        put("pinScreen", value.optBoolean("pinScreen", false))
        put("oled", value.optBoolean("oled", true))
        put("thermalProtection", value.optBoolean("thermalProtection", true))
        put("sleepOffline", value.optBoolean("sleepOffline", false))
        put("sleepIdle", value.optBoolean("sleepIdle", false))
        put("batteryProtection", value.optBoolean("batteryProtection", true))
        put("batteryFloor", value.optInt("batteryFloor", 30).coerceIn(5, 95))
        put("sensors", value.optBoolean("sensors", true))
        put("zoom", zoomLevel(value.optInt("zoom", 100)))
        put("graphics", value.optString("graphics").takeIf { it in GRAPHICS } ?: "auto")
    }
}
