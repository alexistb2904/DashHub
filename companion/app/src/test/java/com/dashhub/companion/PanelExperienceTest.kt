package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class PanelExperienceTest {
    @Test
    fun presetsChooseLocalScreenBehaviorOnly() {
        val occasional = UsageMode.fromKey("occasional")!!
        assertEquals("system", occasional.awake)
        assertTrue(occasional.autoOpen)
        assertEquals(0, occasional.idleMinutes)
        val dedicated = UsageMode.fromKey("dedicated")!!
        assertEquals("charging", dedicated.awake)
        assertTrue(dedicated.autoOpen)
        assertEquals(3, dedicated.idleMinutes)
        assertNull(UsageMode.fromKey("launcher"))
    }

    @Test
    fun batteryProtectionHoldsTheScreenUntilTheChosenLevel() {
        assertTrue(holdScreen("always", charging = false, battery = 31, protection = true, floor = 30))
        assertFalse(holdScreen("always", charging = false, battery = 30, protection = true, floor = 30))
        assertFalse(holdScreen("always", charging = false, battery = null, protection = true, floor = 30))
        assertTrue(holdScreen("always", charging = false, battery = 5, protection = false, floor = 30))
        assertTrue(holdScreen("always", charging = true, battery = 5, protection = true, floor = 30))
        assertFalse(holdScreen("charging", charging = false, battery = 90, protection = false, floor = 30))
        assertFalse(holdScreen("system", charging = true, battery = 90, protection = true, floor = 30))
    }

    @Test
    fun expandedLayoutUsesAvailableWidthAndAccessibilityScale() {
        assertFalse(isExpandedPanel(400, 1f))
        assertTrue(isExpandedPanel(720, 1f))
        assertTrue(isExpandedPanel(988, 1.15f))
        assertFalse(isExpandedPanel(720, 1.5f))
        assertTrue(isExpandedPanel(1080, 1.5f))
    }
}
