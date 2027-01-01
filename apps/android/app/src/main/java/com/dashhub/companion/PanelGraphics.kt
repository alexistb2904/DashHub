package com.dashhub.companion

import android.app.ActivityManager
import android.content.Context
import android.os.Build

internal val GRAPHICS = listOf("auto", "quality", "normal", "performance")

/** [performanceClass] is what the maker certified the device for, 0 when it says nothing. */
internal fun autoGraphics(sdk: Int, memoryMb: Long, lowRam: Boolean, performanceClass: Int) = when {
    lowRam || memoryMb < 3_300 || sdk < 28 -> "performance"
    performanceClass >= 31 -> "quality"
    else -> "normal"
}

internal fun Context.autoGraphics(): String {
    val manager = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
    val memory = ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
    return autoGraphics(Build.VERSION.SDK_INT, memory.totalMem / 1_048_576, manager.isLowRamDevice,
        if (Build.VERSION.SDK_INT >= 31) Build.VERSION.MEDIA_PERFORMANCE_CLASS else 0)
}

internal fun graphicsScript(level: String) = "document.documentElement.dataset.graphics='$level'"
