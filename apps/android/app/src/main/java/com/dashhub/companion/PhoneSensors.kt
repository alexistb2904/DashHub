package com.dashhub.companion

import androidx.core.content.ContextCompat
import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager

internal class PhoneSensors(context: Context, private val changed: (urgent: Boolean) -> Unit, private val approached: () -> Unit) : SensorEventListener {
    private val manager = ContextCompat.getSystemService(context, SensorManager::class.java)
    val readings = SensorReadings()

    fun start() {
        val manager = manager ?: return
        for (type in intArrayOf(Sensor.TYPE_LIGHT, Sensor.TYPE_PROXIMITY, Sensor.TYPE_ACCELEROMETER))
            manager.getDefaultSensor(type)?.let { manager.registerListener(this, it, SensorManager.SENSOR_DELAY_NORMAL) }
    }

    fun stop() {
        manager?.unregisterListener(this)
        readings.clear()
    }

    override fun onSensorChanged(event: SensorEvent) {
        val values = event.values
        when (event.sensor.type) {
            Sensor.TYPE_LIGHT -> if (readings.light(values[0])) changed(false)
            Sensor.TYPE_PROXIMITY -> if (readings.near(values[0], event.sensor.maximumRange)) {
                if (readings.near == true) approached()
                changed(true)
            }
            Sensor.TYPE_ACCELEROMETER -> if (readings.motion(values[0], values[1], values[2], event.timestamp / 1_000_000)) changed(true)
        }
    }

    override fun onAccuracyChanged(sensor: Sensor, accuracy: Int) = Unit
}
