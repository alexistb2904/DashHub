package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class SensorReadingsTest {
    @Test
    fun lightSendsOnlyNoticeableChanges() {
        val readings = SensorReadings()
        assertTrue(readings.light(100.4f))
        assertEquals(100, readings.light)
        assertFalse(readings.light(115f))
        assertTrue(readings.light(121f))
        assertTrue(readings.light(3f))
        assertFalse(readings.light(0f))
        assertFalse(readings.light(7f))
        assertTrue(readings.light(9f))
        assertTrue(readings.light(1_000_000f))
        assertEquals(SensorReadings.MAX_LUX, readings.light)
        assertTrue(SensorReadings().light(-3f))
    }

    @Test
    fun proximitySendsEachFlip() {
        val readings = SensorReadings()
        assertTrue(readings.near(0f, 5f))
        assertEquals(true, readings.near)
        assertFalse(readings.near(1f, 5f))
        assertTrue(readings.near(5f, 5f))
        assertEquals(false, readings.near)
        assertFalse(readings.near(8f, 10f))
        assertTrue(readings.near(0f, 1f))
    }

    @Test
    fun motionStaysOnUntilStill() {
        val readings = SensorReadings()
        assertTrue(readings.motion(0f, 0f, 9.8f, 0))
        assertEquals(false, readings.moving)
        assertFalse(readings.motion(0.05f, 0f, 9.81f, 200))
        assertTrue(readings.motion(3f, 1f, 9f, 400))
        assertEquals(true, readings.moving)
        assertFalse(readings.motion(3f, 1f, 9f, 3_300))
        assertTrue(readings.motion(3f, 1f, 9f, 3_400))
        assertEquals(false, readings.moving)
    }

    @Test
    fun clearedReadingsSendNothing() {
        val readings = SensorReadings()
        readings.light(40f)
        readings.near(0f, 5f)
        readings.motion(0f, 0f, 9.8f, 0)
        assertEquals(setOf("light", "near", "moving"), readings.json().keys().asSequence().toSet())
        readings.clear()
        assertEquals(0, readings.json().length())
        assertTrue(readings.near(0f, 5f))
    }
}
