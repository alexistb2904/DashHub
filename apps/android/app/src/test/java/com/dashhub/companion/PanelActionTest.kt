package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class PanelActionTest {
    @Test
    fun onlyKnownSettingsShortcutsAreAccepted() {
        assertEquals(OPEN_COMPANION_SETTINGS, panelAction("id_1", OPEN_COMPANION_SETTINGS)?.kind)
        assertEquals(OPEN_ANDROID_SETTINGS, panelAction("id_2", OPEN_ANDROID_SETTINGS)?.kind)
        assertNull(panelAction("https://example.com", OPEN_ANDROID_SETTINGS))
        assertNull(panelAction("id_3", "open_url"))
    }

    @Test
    fun repeatedReceiptDoesNotReopenSettingsAfterRestoring() {
        val action = PanelAction("settings-1", OPEN_COMPANION_SETTINGS)
        val seen = ActionReceipts()
        assertFalse(seen.alreadyHandled(action))
        assertEquals(PanelActionAck(action.id, "opened"), seen.record(action, true))
        val next = ActionReceipts().also { it.restore(seen.pending()!!) }
        assertTrue(next.alreadyHandled(action))
        assertEquals(PanelActionAck("settings-2", "blocked"),
            next.record(PanelAction("settings-2", OPEN_ANDROID_SETTINGS), false))
    }
}
