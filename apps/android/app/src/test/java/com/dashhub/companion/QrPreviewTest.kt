package com.dashhub.companion

import org.junit.Assert.assertEquals
import org.junit.Test

class QrPreviewTest {
    private val hd = QrFrameSize(1920, 1080)

    @Test fun portraitDoesNotRotateAnAlreadyOrientedTexture() {
        val p = qrPreviewTransform(hd, QrFrameSize(1080, 1920), 90, 0)
        assertEquals(0, p.rotation)
        assertEquals(1f, p.scaleX, 0.001f)
        assertEquals(1f, p.scaleY, 0.001f)
    }

    @Test fun widescreenAndReverseLandscapeRotateOnlyWithTheDisplay() {
        for (rotation in listOf(90, 270)) {
            val p = qrPreviewTransform(hd, QrFrameSize(1920, 1080), 90, rotation)
            assertEquals(-rotation, p.rotation)
            assertEquals(1080f / 1920, p.scaleX, 0.001f)
            assertEquals(1920f / 1080, p.scaleY, 0.001f)
        }
        assertEquals(-180, qrPreviewTransform(hd, QrFrameSize(1080, 1920), 90, 180).rotation)
    }

    @Test fun tallPhonesCropWithoutDistortingTheImage() {
        val p = qrPreviewTransform(hd, QrFrameSize(1080, 2340), 270, 0)
        assertEquals(2340f / 1920, p.scaleX, 0.001f)
        assertEquals(1f, p.scaleY, 0.001f)
    }

    @Test fun naturalLandscapeTabletDoesNotInheritPhoneOrientation() {
        val p = qrPreviewTransform(hd, QrFrameSize(1280, 800), 0, 0)
        assertEquals(0, p.rotation)
        assertEquals(10f / 9, p.scaleX, 0.001f)
        assertEquals(1f, p.scaleY, 0.001f)
    }

    @Test fun choosesHdOnModernDevicesAndKeepsLowResolutionFallback() {
        val sd = QrFrameSize(640, 480)
        assertEquals(hd, qrPreferredPreview(listOf(sd, hd, QrFrameSize(3840, 2160)), QrFrameSize(1080, 2340), 90, 0))
        assertEquals(sd, qrPreferredPreview(listOf(sd), QrFrameSize(1080, 2340), 90, 0))
        assertEquals(QrFrameSize(1440, 1080), qrPreferredPreview(listOf(sd, hd, QrFrameSize(1440, 1080)), QrFrameSize(1280, 960), 0, 0))
    }
}
