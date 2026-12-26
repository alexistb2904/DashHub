package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class PanelZoomTest {
    @Test
    fun unknownLevelsFallBackToActualSize() {
        assertEquals(125, zoomLevel(125))
        assertEquals(100, zoomLevel(0))
        assertEquals(100, zoomLevel(130))
    }

    @Test
    fun actualSizeLeavesThePageViewportAlone() {
        assertNull(zoomViewport(1280f, 100))
        assertNull(zoomViewport(0f, 150))
    }

    @Test
    fun theLayoutWidthShrinksAsTheScaleGrows() {
        assertEquals("width=1024.00, initial-scale=1.25, minimum-scale=1.25, maximum-scale=1.25, user-scalable=no", zoomViewport(1280f, 125))
        assertEquals("width=1600.00, initial-scale=0.80, minimum-scale=0.80, maximum-scale=0.80, user-scalable=no", zoomViewport(1280f, 80))
        assertEquals("width=853.33, initial-scale=1.50, minimum-scale=1.50, maximum-scale=1.50, user-scalable=no", zoomViewport(1280f, 150))
    }

    @Test
    fun theCameraHoleReachesThePageInItsOwnPixels() {
        val sides = intArrayOf(0, 96, 0, 0)
        assertTrue(cutoutScript(sides, 3f, 100).contains("'--safe-t','32.0px'"))
        assertTrue(cutoutScript(sides, 3f, 200).contains("'--safe-t','16.0px'"))
        assertTrue(cutoutScript(sides, 3f, 100).contains("'--safe-l','0.0px'"))
    }

    @Test
    fun theScriptRestoresThePageViewportAtActualSize() {
        assertTrue(zoomScript(null).endsWith("(null)"))
        assertTrue(zoomScript(zoomViewport(1280f, 125)).endsWith("('width=1024.00, initial-scale=1.25, minimum-scale=1.25, maximum-scale=1.25, user-scalable=no')"))
    }
}
