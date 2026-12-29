package com.dashhub.companion

import org.junit.Assert.assertEquals
import org.junit.Test

class BatteryHealthTest {
    @Test fun thresholdsAndUnknownMeasurements() {
        assertEquals(0, batteryThermalLevel(null, null))
        assertEquals(0, batteryThermalLevel(349, 0))
        assertEquals(1, batteryThermalLevel(350, 0))
        assertEquals(2, batteryThermalLevel(400, 0))
        assertEquals(3, batteryThermalLevel(450, 0))
        assertEquals(3, batteryThermalLevel(null, 4))
        assertEquals(2, batteryThermalLevel(300, 3))
    }

    @Test fun coolingEscalatesImmediatelyAndRecoversSlowly() {
        val policy = CoolingPolicy()
        assertEquals(3, policy.update(460, 0, 0))
        assertEquals(3, policy.update(440, 0, 1000))
        assertEquals(3, policy.update(420, 0, 2000))
        assertEquals(3, policy.update(420, 0, 121999))
        assertEquals(2, policy.update(420, 0, 122000))
        assertEquals(3, policy.update(460, 0, 122001))
    }

    @Test fun manufacturerGuidanceIsNotCapabilityDetection() {
        assertEquals("samsung", chargeGuide("Samsung"))
        assertEquals("google", chargeGuide("Google"))
        assertEquals("lenovo", chargeGuide("LENOVO"))
        assertEquals("generic", chargeGuide("Unknown"))
    }
}
