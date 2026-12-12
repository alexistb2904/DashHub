package com.dashhub.companion

internal enum class UsageMode(val key: String, val awake: String, val idleMinutes: Int, val autoOpen: Boolean) {
    OCCASIONAL("occasional", "system", 0, true),
    DEDICATED("dedicated", "charging", 3, true);

    companion object {
        fun fromKey(key: String?) = entries.firstOrNull { it.key == key }
    }
}

internal fun holdScreen(awake: String, charging: Boolean, battery: Int?, protection: Boolean, floor: Int): Boolean {
    val wanted = awake == "always" || (awake == "charging" && charging)
    return wanted && (charging || !protection || (battery != null && battery > floor))
}

internal fun isExpandedPanel(availableDp: Int, fontScale: Float): Boolean =
    availableDp >= (680 * fontScale.coerceAtLeast(1f)).toInt()
