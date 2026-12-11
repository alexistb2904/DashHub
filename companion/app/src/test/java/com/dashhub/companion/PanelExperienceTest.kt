package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class PanelExperienceTest {
    @Test
    fun presetsChooseLocalScreenBehaviorOnly() {
        val occasional = UsageMode.fromKey("occasional")!!
        assertEquals("system", occasional.awake)
        assertFalse(occasional.autoOpen)
        assertEquals(0, occasional.idleMinutes)
        val dedicated = UsageMode.fromKey("dedicated")!!
        assertEquals("charging", dedicated.awake)
        assertTrue(dedicated.autoOpen)
        assertTrue(dedicated.oled)
        assertEquals(3, dedicated.idleMinutes)
        assertNull(UsageMode.fromKey("launcher"))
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
