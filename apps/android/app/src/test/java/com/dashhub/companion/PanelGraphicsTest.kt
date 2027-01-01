package com.dashhub.companion

import org.junit.Assert.assertEquals
import org.junit.Test

class PanelGraphicsTest {
    @Test
    fun automaticFollowsTheDevice() {
        assertEquals("performance", autoGraphics(sdk = 33, memoryMb = 2_800, lowRam = false, performanceClass = 0))
        assertEquals("performance", autoGraphics(sdk = 34, memoryMb = 3_800, lowRam = true, performanceClass = 0))
        assertEquals("performance", autoGraphics(sdk = 27, memoryMb = 5_600, lowRam = false, performanceClass = 0))
        assertEquals("normal", autoGraphics(sdk = 33, memoryMb = 5_600, lowRam = false, performanceClass = 0))
        assertEquals("quality", autoGraphics(sdk = 33, memoryMb = 7_400, lowRam = false, performanceClass = 33))
    }
}
