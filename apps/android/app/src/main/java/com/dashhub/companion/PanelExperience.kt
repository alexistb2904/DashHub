package com.dashhub.companion

import android.app.ActivityManager
import android.app.role.RoleManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build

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

internal fun idleStyle(saved: String) = if (saved == "clock" || saved == "page") saved else "black"

internal fun dimFor(hosted: Boolean, offline: Boolean, quietMs: Long, timeoutMs: Long): String? = when {
    hosted && quietMs < 40_000 -> null
    offline -> "offline"
    timeoutMs > 0 && quietMs >= timeoutMs -> "idle"
    else -> null
}

internal fun keepsPage(reason: String, hosted: Boolean, idleStyle: String, live: Boolean) =
    reason != "thermal" && (hosted || (reason == "idle" && idleStyle == "page" && live))

internal fun isExpandedPanel(availableDp: Int, fontScale: Float): Boolean =
    availableDp >= (680 * fontScale.coerceAtLeast(1f)).toInt()

// Android 5 only says whether a lock is on. DashHub is never device owner, so that lock is screen pinning.
@Suppress("DEPRECATION")
internal fun ActivityManager.lockTask() = when {
    Build.VERSION.SDK_INT >= 23 -> lockTaskModeState
    isInLockTaskMode -> ActivityManager.LOCK_TASK_MODE_PINNED
    else -> ActivityManager.LOCK_TASK_MODE_NONE
}

internal fun Context.isHomeApp(): Boolean {
    if (Build.VERSION.SDK_INT >= 29) return getSystemService(RoleManager::class.java)?.isRoleHeld(RoleManager.ROLE_HOME) == true
    return packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),
        PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName == packageName
}
