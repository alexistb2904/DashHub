package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class PanelKeeperTest {
    private val released = mutableListOf<String>()
    private val keeper = PanelKeeper<String>(ttlMs = 1_000) { released += it }

    @Test
    fun theSameDashboardComesBackOnce() {
        keeper.keep("http://pc.local:8765/", "page", now = 0)
        assertTrue(keeper.holding)
        assertEquals("page", keeper.take("http://pc.local:8765/", now = 999))
        assertNull(keeper.take("http://pc.local:8765/", now = 999))
        assertTrue(released.isEmpty())
    }

    @Test
    fun anotherAddressReleasesTheKeptPage() {
        keeper.keep("http://pc.local:8765/", "page", now = 0)
        assertNull(keeper.take("http://other.local:8765/", now = 10))
        assertEquals(listOf("page"), released)
        assertFalse(keeper.holding)
    }

    @Test
    fun anOldPageIsReleasedInsteadOfShown() {
        keeper.keep("a", "page", now = 0)
        keeper.expire(now = 500)
        assertTrue(keeper.holding)
        keeper.expire(now = 1_000)
        assertEquals(listOf("page"), released)
        keeper.keep("a", "second", now = 0)
        assertNull(keeper.take("a", now = 1_000))
        assertEquals(listOf("page", "second"), released)
    }

    @Test
    fun keepingANewPageReleasesTheOldOne() {
        keeper.keep("a", "first", now = 0)
        keeper.keep("b", "second", now = 1)
        assertEquals(listOf("first"), released)
        assertEquals("second", keeper.take("b", now = 2))
    }
}
