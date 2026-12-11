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

    private fun sanitize(value: JSONObject) = JSONObject().apply {
        put("address", lanScreenUrl(value.optString("address")) ?: "")
        put("autoOpen", value.optBoolean("autoOpen", true))
        put("fullScreen", value.optBoolean("fullScreen", true))
        put("awake", value.optString("awake").takeIf { it in setOf("never", "charging", "always") } ?: "charging")
        put("idleMinutes", value.optInt("idleMinutes", 3).coerceIn(0, 60))
        put("activeBrightness", value.optInt("activeBrightness", 65).coerceIn(5, 100))
        put("idleBrightness", value.optInt("idleBrightness", 4).coerceIn(1, 20))
        put("idleStyle", if (value.optString("idleStyle") == "clock") "clock" else "black")
        put("dimOffline", value.optBoolean("dimOffline", true))
        put("pinScreen", value.optBoolean("pinScreen", false))
    }
}
