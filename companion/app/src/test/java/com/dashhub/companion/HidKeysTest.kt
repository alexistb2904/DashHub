package com.dashhub.companion

import android.bluetooth.BluetoothClass
import org.junit.Assert.*
import org.junit.Test

class HidKeysTest {
    private fun typed(text: String, layout: KeyLayout) = strokes(text, layout).map { it.mods to it.key }

    @Test
    fun lettersFollowTheLayoutOfTheOtherDevice() {
        assertEquals(listOf(0 to 0x04, MOD_SHIFT to 0x04), typed("aA", KeyLayout.US))
        assertEquals(listOf(0 to 0x14, MOD_SHIFT to 0x14), typed("aA", KeyLayout.FR))
        assertEquals(listOf(0 to 0x1C, 0 to 0x1D), typed("zy", KeyLayout.DE))
        assertEquals(listOf(MOD_SHIFT to 0x1E, 0 to 0x1F, MOD_ALTGR to 0x27), typed("1é@", KeyLayout.FR))
        assertEquals(listOf(MOD_ALTGR to 0x14, MOD_ALTGR to 0x08), typed("@€", KeyLayout.DE))
        assertEquals(listOf(MOD_ALTGR to 0x1F, 0 to 0x33), typed("@ñ", KeyLayout.ES))
        assertEquals(listOf(MOD_ALTGR to 0x33, 0 to 0x2E), typed("@ì", KeyLayout.IT))
        assertEquals(listOf(MOD_SHIFT to 0x34, MOD_SHIFT to 0x20), typed("@£", KeyLayout.UK))
    }

    @Test
    fun everyLayoutWritesThePlainCharacters() {
        // An Italian keyboard really has no ` and no ~.
        for (layout in KeyLayout.entries) for (char in (' '..'~').filter { layout != KeyLayout.IT || it !in "`~" })
            assertTrue("$layout $char", strokes(char.toString(), layout).isNotEmpty())
    }

    @Test
    fun accentsUseDeadKeysOrAreLeftOut() {
        assertEquals(listOf(0 to 0x2F, 0 to 0x08), typed("ê", KeyLayout.FR))
        assertEquals(listOf(MOD_SHIFT to 0x2F, MOD_SHIFT to 0x08), typed("Ë", KeyLayout.FR))
        assertEquals(listOf(0 to 0x34, 0 to 0x04), typed("á", KeyLayout.ES))
        assertEquals(listOf(0 to 0x35, 0 to 0x2C), typed("^", KeyLayout.DE))
        assertEquals(typed("e'", KeyLayout.US), typed("é’", KeyLayout.US))
        assertEquals(emptyList<Pair<Int, Int>>(), typed("日😀", KeyLayout.US))
        assertEquals(listOf(0 to 0x28, 0 to 0x2B), typed("\r\n\t", KeyLayout.US))
    }

    @Test
    fun shortcutsAreReadAsTheEditorWritesThem() {
        val copy = shortcut("ctrl+c", KeyLayout.FR)!!
        assertEquals(MOD_CTRL to listOf(0x06), copy.mods to copy.keys)
        assertEquals(listOf(0x14), shortcut("Ctrl + A", KeyLayout.FR)!!.keys)
        assertEquals(MOD_GUI or MOD_SHIFT, shortcut("cmd+shift+1", KeyLayout.FR)!!.mods)
        assertEquals(listOf(0x3A, 0x45, 0x68, 0x73), listOf("f1", "f12", "f13", "f24").map { shortcut(it, KeyLayout.US)!!.keys[0] })
        assertEquals(listOf(0x62, 0x59, 0x61), listOf("numpad0", "numpad1", "numpad9").map { shortcut(it, KeyLayout.US)!!.keys[0] })
        assertEquals(0xCD, shortcut("mediaplay", KeyLayout.US)!!.media)
        assertEquals(MOD_GUI to emptyList<Int>(), shortcut("win", KeyLayout.US)!!.let { it.mods to it.keys })
        assertNull(shortcut("ctrl+nothing", KeyLayout.US))
        assertNull(shortcut("", KeyLayout.US))
    }

    @Test
    fun reportsMatchTheDescriptor() {
        assertArrayEquals(byteArrayOf(1, 0, 6, 0, 0, 0, 0, 0), keyReport(MOD_CTRL, listOf(6)))
        assertArrayEquals(byteArrayOf(1, -5, 127, -1, 2), mouseReport(1, -5, 127, -1, 2))
        assertArrayEquals(byteArrayOf(0x23, 0x02), mediaReport(0x223))
        // Walks the descriptor and adds up the bits of each input report.
        val bits = mutableMapOf<Int, Int>()
        var at = 0; var id = 0; var size = 0; var count = 0; var depth = 0
        while (at < HID_DESCRIPTOR.size) {
            val head = HID_DESCRIPTOR[at].toInt() and 0xFF
            val length = intArrayOf(0, 1, 2, 4)[head and 3]
            val value = (1..length).sumOf { (HID_DESCRIPTOR[at + it].toInt() and 0xFF) shl (8 * (it - 1)) }
            when (head and 0xFC) {
                0x84 -> id = value
                0x74 -> size = value
                0x94 -> count = value
                0x80 -> bits[id] = (bits[id] ?: 0) + size * count
                0xA0 -> depth++
                0xC0 -> depth--
            }
            at += length + 1
        }
        assertEquals(HID_DESCRIPTOR.size, at)
        assertEquals(0, depth)
        assertEquals(mapOf(REPORT_KEYS to 64, REPORT_MOUSE to 40, REPORT_MEDIA to 16), bits)
    }

    @Test
    fun longMovesAreSplitWithoutLosingAnything() {
        for ((x, y) in listOf(0 to 0, 1 to -1, 127 to 0, 128 to -300, -1000 to 7)) {
            val parts = splitMove(x, y)
            assertEquals(x to y, parts.sumOf { it.first } to parts.sumOf { it.second })
            assertTrue(parts.all { it.first in -127..127 && it.second in -127..127 })
        }
    }

    @Test
    fun aComposedWordOnlySendsWhatChanged() {
        assertEquals(0 to "l", typedChange("hel", "hell"))
        assertEquals(2 to "p", typedChange("hello", "help"))
        assertEquals(1 to "", typedChange("a😀", "a"))
        assertEquals(0 to "", typedChange("same", "same"))
    }

    private class Log : PadGesture.Out {
        val said = mutableListOf<String>()
        override fun move(x: Float, y: Float) { said += "move ${x.toInt()} ${y.toInt()}" }
        override fun scroll(x: Float, y: Float) { said += "scroll ${x.toInt()} ${y.toInt()}" }
        override fun click(button: String, hold: String) { said += "$button $hold" }
    }

    @Test
    fun fingersMoveScrollClickAndDrag() {
        val log = Log()
        val pad = PadGesture(log)
        pad.down(0, 10f, 10f, 0); pad.move(0, 12f, 10f); pad.up(0, 100)
        assertEquals(listOf("left click"), log.said)
        // The next press right after the tap holds the button.
        pad.down(0, 10f, 10f, 200); pad.move(0, 20f, 10f); pad.move(0, 25f, 13f); pad.up(0, 900)
        assertEquals(listOf("left click", "left down", "move 5 3", "left up"), log.said)
        log.said.clear()
        pad.down(0, 0f, 0f, 2000); pad.down(1, 50f, 0f, 2010); pad.up(1, 2090); pad.up(0, 2100)
        assertEquals(listOf("right click"), log.said)
        log.said.clear()
        pad.down(0, 0f, 0f, 3000); pad.down(1, 50f, 0f, 3010); pad.move(0, 0f, 10f); pad.move(1, 50f, 20f); pad.up(1, 3100); pad.up(0, 3110)
        assertEquals(listOf("scroll 0 10"), log.said)
        log.said.clear()
        pad.down(0, 0f, 0f, 4000); pad.up(0, 4600)
        assertEquals("a long press does nothing", emptyList<String>(), log.said)
        pad.down(0, 0f, 0f, 5000); pad.up(0, 5050); pad.down(0, 0f, 0f, 5100); pad.cancel()
        assertEquals(listOf("left click", "left down", "left up"), log.said)
    }

    @Test
    fun onlyDevicesThatCanBeControlledAreListed() {
        assertTrue(controllable(BluetoothClass.Device.Major.COMPUTER, BluetoothClass.Device.COMPUTER_LAPTOP))
        assertTrue(controllable(BluetoothClass.Device.Major.AUDIO_VIDEO, BluetoothClass.Device.AUDIO_VIDEO_VIDEO_DISPLAY_AND_LOUDSPEAKER))
        assertTrue(controllable(BluetoothClass.Device.Major.UNCATEGORIZED, 0x1F00))
        assertFalse(controllable(BluetoothClass.Device.Major.AUDIO_VIDEO, BluetoothClass.Device.AUDIO_VIDEO_HEADPHONES))
        assertFalse(controllable(BluetoothClass.Device.Major.WEARABLE, BluetoothClass.Device.WEARABLE_WRIST_WATCH))
    }

    @Test
    fun infraredSignalsStayWithinWhatAndroidAccepts() {
        assertTrue(validSignal(38_000, intArrayOf(9000, 4500, 560, 560)))
        assertFalse(validSignal(38_000, intArrayOf(9000)))
        assertFalse(validSignal(0, intArrayOf(9000, 4500)))
        assertFalse(validSignal(38_000, intArrayOf(9000, -1)))
        assertFalse(validSignal(38_000, IntArray(10) { 400_000 }))
    }
}
