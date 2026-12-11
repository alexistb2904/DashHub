package com.dashhub.companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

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
}
