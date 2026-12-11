package com.dashhub.companion

internal enum class UsageMode(val key: String, val awake: String, val idleMinutes: Int, val autoOpen: Boolean, val oled: Boolean) {
    OCCASIONAL("occasional", "system", 0, false, false),
    DEDICATED("dedicated", "charging", 3, true, true);

    companion object {
        fun fromKey(key: String?) = entries.firstOrNull { it.key == key }
    }
}

internal fun isExpandedPanel(availableDp: Int, fontScale: Float): Boolean =
    availableDp >= (680 * fontScale.coerceAtLeast(1f)).toInt()
