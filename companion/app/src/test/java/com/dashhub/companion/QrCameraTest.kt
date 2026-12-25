package com.dashhub.companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class QrCameraTest {
    @Test fun prefersLogicalStandardRearEvenWhenUltrawideIsListedFirst() {
        val cameras = listOf(
            QrLens("3", true, false, listOf(13.0)),
            QrLens("1", false, false, listOf(25.0)),
            QrLens("7", true, false, listOf(24.0)),
            QrLens("rear", true, true, listOf(13.0, 24.0, 69.0)),
        )
        assertEquals(listOf("rear", "7", "3", "1"), rankQrLenses(cameras).map { it.id })
    }

    @Test fun knownWideLensWinsOverLogicalUltrawideWithoutMainLensMetadata() {
        assertEquals("main", rankQrLenses(listOf(
            QrLens("logical", true, true, listOf(13.0)),
            QrLens("main", true, false, listOf(25.0)),
            QrLens("unknown", true, false, emptyList()),
        )).first().id)
    }

    @Test fun equivalentFocalLengthHandlesDifferentSensorSizes() {
        assertEquals(24.0, equivalentFocalLength(6f, 8.65f, 6.50f)!!, 0.1)
        assertNull(equivalentFocalLength(Float.POSITIVE_INFINITY, 8f, 6f))
    }

    @Test fun zoomStartsAtOneAndManualZoomRespectsNativeBounds() {
        assertEquals(1f, qrZoom(1f, 10f, 0.5f), 0f)
        assertEquals(0.5f, qrZoom(0.1f, 10f, 0.5f), 0f)
        assertEquals(2f, qrZoom(7f, 2f), 0f)
        assertEquals(1f, qrZoom(Float.NaN, 0.3f), 0f)
        assertEquals(1.2f, qrZoom(1f, 4f, 1.2f), 0f)
    }

    @Test fun zoomsOnASmallCodeWithoutPushingItOutOfTheFrame() {
        fun code(x: Float, y: Float, half: Float) = listOf(x - half to y - half, x + half to y - half, x - half to y + half)
        assertEquals(3f, qrZoomIn(code(640f, 480f, 50f), 1280, 960), 0f)
        assertEquals(1f, qrZoomIn(code(640f, 480f, 420f), 1280, 960), 0f)
        assertEquals(1f, qrZoomIn(code(1150f, 480f, 50f), 1280, 960), 0f)
        assertEquals(1f, qrZoomIn(emptyList(), 1280, 960), 0f)
        val corners = code(800f, 480f, 60f)
        val zoom = qrZoomIn(corners, 1280, 960)
        assertTrue(zoom > 1.5f && corners.all { (x, y) -> abs(x - 640) * zoom < 640 && abs(y - 480) * zoom < 480 })
    }

    @Test fun looksThroughTheLensesTheZoomReaches() {
        assertEquals(listOf(1f, 2f, 0.6f), qrSweep(0.6f, 10f))
        assertEquals(listOf(1f, 2f), qrSweep(1f, 4f))
        assertEquals(listOf(1f), qrSweep(1f, 1f))
    }
}
