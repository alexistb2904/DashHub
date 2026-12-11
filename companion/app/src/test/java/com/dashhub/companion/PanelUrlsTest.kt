package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test
import java.net.URI

class PanelUrlsTest {
    @Test
    fun acceptsOrdinaryLanAddress() {
        assertEquals("http://192.168.1.55:8765/", lanScreenUrl("http://192.168.1.55:8765"))
        assertEquals("https://dashhub.local/", lanScreenUrl("https://dashhub.local/"))
    }

    @Test
    fun keepsLocalAndAdminOriginsOutOfManualSetup() {
        listOf(
            "http://127.0.0.2:8765/", "http://localhost.:8765/", "http://[::1]:8765/",
            "file:///system/etc/hosts", "http://foo.local/edit", "http://foo.local/?usb=secret",
            "http://user:pass@foo.local/", "javascript:alert(1)", "https://foo.local:65536/",
        ).forEach { assertNull(it, lanScreenUrl(it)) }
    }

    @Test
    fun usbRequiresAnExplicitLoopbackBootstrap() {
        val token = "z".repeat(32)
        val valid = "http://127.0.0.1:56000/?usb=$token&profile=Coding%20Deck"
        assertEquals(valid, usbScreenUrl(valid))
        assertEquals("http://127.0.0.1:56000/?profile=Coding%20Deck", dashboardUrl(URI(valid)))
        listOf(
            "http://127.0.0.1/?usb=$token", "http://127.0.0.1:56000/",
            "http://dashhub.local:56000/?usb=$token", "http://127.0.0.1:56000/edit?usb=$token",
            "http://127.0.0.1:56000/?usb=short", "http://127.0.0.1:56000/?usb=$token&admin=1",
        ).forEach { assertNull(it, usbScreenUrl(it)) }
    }

    @Test
    fun pairingCodeCannotChangeOriginOrCarryAnExtraAction() {
        val token = "z".repeat(32)
        assertEquals(PairingLink("http://192.168.1.55:8765/", token),
            pairingLink("http://192.168.1.55:8765/?companion_pair=$token"))
        listOf(
            "http://127.0.0.1:8765/?companion_pair=$token",
            "http://pc.local/edit?companion_pair=$token",
            "http://pc.local/?companion_pair=$token&admin=1",
            "http://user:pass@pc.local/?companion_pair=$token",
            "http://pc.local/?companion_pair=short",
        ).forEach { assertNull(it, pairingLink(it)) }
    }

    @Test
    fun companionMarkerNeverIncludesTheBootstrapTicket() {
        val address = URI("http://127.0.0.1:50000/?usb=${"z".repeat(32)}&profile=Desk")
        assertEquals("http://127.0.0.1:50000/?profile=Desk&companion=1", companionDashboardUrl(address))
        assertEquals("http://pc.local/?companion=1", companionDashboardUrl(URI("http://pc.local/")))
    }

    @Test
    fun mainFrameCannotChangeOrigin() {
        val allowed = URI("https://dashhub.local/")
        assertTrue(sameOrigin(allowed, URI("https://DASHHUB.local:443/")))
        assertFalse(sameOrigin(allowed, URI("http://dashhub.local/")))
        assertFalse(sameOrigin(allowed, URI("https://dashhub.local:8765/")))
        assertFalse(sameOrigin(allowed, URI("https://example.com/")))
    }
}
