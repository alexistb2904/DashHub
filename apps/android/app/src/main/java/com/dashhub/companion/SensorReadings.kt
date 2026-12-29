package com.dashhub.companion

import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sqrt

internal class SensorReadings {
    var light: Int? = null
        private set
    var near: Boolean? = null
        private set
    var moving: Boolean? = null
        private set
    private var last: FloatArray? = null
    private var shakenAt: Long? = null

    /** Each call returns whether the change is worth sending to the PC. */
    fun light(lux: Float): Boolean {
        val value = lux.roundToInt().coerceIn(0, MAX_LUX)
        val old = light
        if (old != null && abs(value - old) < maxOf(LIGHT_STEP, (old * LIGHT_RATIO).roundToInt())) return false
        light = value
        return true
    }

    fun near(distance: Float, range: Float): Boolean {
        val value = distance < minOf(range, NEAR_CM)
        if (value == near) return false
        near = value
        return true
    }

    fun motion(x: Float, y: Float, z: Float, now: Long): Boolean {
        val previous = last
        last = floatArrayOf(x, y, z)
        if (previous != null) {
            val dx = x - previous[0]
            val dy = y - previous[1]
            val dz = z - previous[2]
            if (sqrt(dx * dx + dy * dy + dz * dz) > SHAKE) shakenAt = now
        }
        val value = shakenAt?.let { now - it < STILL_MS } == true
        if (value == moving) return false
        moving = value
        return true
    }

    fun clear() {
        light = null
        near = null
        moving = null
        last = null
        shakenAt = null
    }

    fun json() = JSONObject().apply {
        light?.let { put("light", it) }
        near?.let { put("near", it) }
        moving?.let { put("moving", it) }
    }

    companion object {
        const val MAX_LUX = 200_000
        const val LIGHT_STEP = 5
        const val LIGHT_RATIO = 0.2
        const val NEAR_CM = 5f
        const val SHAKE = 1.2f
        const val STILL_MS = 3_000L
    }
}
