package com.dashhub.companion

import java.text.Normalizer
import kotlin.math.hypot

internal const val MOD_CTRL = 0x01
internal const val MOD_SHIFT = 0x02
internal const val MOD_ALT = 0x04
internal const val MOD_GUI = 0x08
internal const val MOD_ALTGR = 0x40

internal const val REPORT_KEYS = 1
internal const val REPORT_MOUSE = 2
internal const val REPORT_MEDIA = 3

/** A keyboard, a mouse with two wheels and media keys, as one USB HID descriptor. */
internal val HID_DESCRIPTOR = intArrayOf(
    0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0x85, REPORT_KEYS,
    0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x08, 0x81, 0x02,
    0x95, 0x01, 0x75, 0x08, 0x81, 0x01,
    0x05, 0x08, 0x19, 0x01, 0x29, 0x05, 0x95, 0x05, 0x75, 0x01, 0x91, 0x02, 0x95, 0x01, 0x75, 0x03, 0x91, 0x01,
    0x05, 0x07, 0x19, 0x00, 0x29, 0x73, 0x15, 0x00, 0x25, 0x73, 0x95, 0x06, 0x75, 0x08, 0x81, 0x00,
    0xC0,
    0x05, 0x01, 0x09, 0x02, 0xA1, 0x01, 0x85, REPORT_MOUSE, 0x09, 0x01, 0xA1, 0x00,
    0x05, 0x09, 0x19, 0x01, 0x29, 0x03, 0x15, 0x00, 0x25, 0x01, 0x95, 0x03, 0x75, 0x01, 0x81, 0x02, 0x95, 0x01, 0x75, 0x05, 0x81, 0x01,
    0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x09, 0x38, 0x15, 0x81, 0x25, 0x7F, 0x75, 0x08, 0x95, 0x03, 0x81, 0x06,
    0x05, 0x0C, 0x0A, 0x38, 0x02, 0x95, 0x01, 0x81, 0x06,
    0xC0, 0xC0,
    0x05, 0x0C, 0x09, 0x01, 0xA1, 0x01, 0x85, REPORT_MEDIA,
    0x15, 0x00, 0x26, 0xFF, 0x03, 0x19, 0x00, 0x2A, 0xFF, 0x03, 0x75, 0x10, 0x95, 0x01, 0x81, 0x00,
    0xC0,
).map(Int::toByte).toByteArray()

internal data class Stroke(val mods: Int, val key: Int)

internal val MEDIA_USAGES = mapOf("play_pause" to 0xCD, "next" to 0xB5, "previous" to 0xB6, "stop" to 0xB7, "mute" to 0xE2, "volume_up" to 0xE9,
    "volume_down" to 0xEA, "home" to 0x223, "back" to 0x224, "search" to 0x221, "brightness_up" to 0x6F, "brightness_down" to 0x70)

private val MODIFIERS = mapOf("ctrl" to MOD_CTRL, "shift" to MOD_SHIFT, "alt" to MOD_ALT, "win" to MOD_GUI, "cmd" to MOD_GUI, "altgr" to MOD_ALTGR)
// The names the shortcut field of the editor writes.
private val NAMED = mapOf("enter" to 0x28, "esc" to 0x29, "backspace" to 0x2A, "tab" to 0x2B, "space" to 0x2C, "capslock" to 0x39, "printscreen" to 0x46,
    "pause" to 0x48, "insert" to 0x49, "home" to 0x4A, "pageup" to 0x4B, "delete" to 0x4C, "end" to 0x4D, "pagedown" to 0x4E,
    "right" to 0x4F, "left" to 0x50, "down" to 0x51, "up" to 0x52) +
    (1..12).associate { "f$it" to 0x39 + it } + (13..24).associate { "f$it" to 0x5B + it } + (0..9).associate { "numpad$it" to if (it == 0) 0x62 else 0x58 + it }
private val SHORTCUT_MEDIA = mapOf("volumeup" to "volume_up", "volumedown" to "volume_down", "volumemute" to "mute", "mediaplay" to "play_pause",
    "medianext" to "next", "mediaprev" to "previous", "mediastop" to "stop")

// The keys that print something, row by row, as on a European keyboard.
private val POSITIONS = intArrayOf(0x35) + (0x1E..0x27).toList() + intArrayOf(0x2D, 0x2E) +
    intArrayOf(0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30) +
    intArrayOf(0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34, 0x31) +
    intArrayOf(0x64, 0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38)
private val NOTHING = " ".repeat(48)

/** A keyboard sends positions, not letters: the device reads them with its own layout, so this one has to match.
 *  Each text holds what the keys print alone, with Shift and with AltGr. A combining accent stands for a dead key. */
internal enum class KeyLayout(val label: String, plain: String, shift: String, altgr: String = NOTHING, both: Map<Char, Int> = emptyMap()) {
    US("English (US)", "`1234567890-=qwertyuiop[]asdfghjkl;'\\ zxcvbnm,./", "~!@#$%^&*()_+QWERTYUIOP{}ASDFGHJKL:\"| ZXCVBNM<>?"),
    UK("English (UK)", "`1234567890-=qwertyuiop[]asdfghjkl;'#\\zxcvbnm,./", "¬!\"£$%^&*()_+QWERTYUIOP{}ASDFGHJKL:@~|ZXCVBNM<>?", "    €" + " ".repeat(43)),
    FR("Français (AZERTY)", "²&é\"'(-è_çà)=azertyuiop\u0302\$qsdfghjklmù*<wxcvbn,;:!", " 1234567890°+AZERTYUIOP\u0308£QSDFGHJKLM%µ>WXCVBN?./§",
        "  \u0303#{[|\u0300\\^@]}  €        ¤" + " ".repeat(23)),
    DE("Deutsch (QWERTZ)", "\u03021234567890ß\u0301qwertzuiopü+asdfghjklöä#<yxcvbnm,.-", "°!\"§$%&/()=?\u0300QWERTZUIOPÜ*ASDFGHJKLÖÄ'>YXCVBNM;:_",
        "  ²³   {[]}\\ @ €        ~" + " ".repeat(12) + "|      µ   "),
    ES("Español", "º1234567890'¡qwertyuiop\u0300+asdfghjklñ\u0301ç<zxcvbnm,.-", "ª!\"·$%&/()=?¿QWERTYUIOP\u0302*ASDFGHJKLÑ\u0308Ç>ZXCVBNM;:_",
        "\\|@#\u0303€¬        €       []          {}" + " ".repeat(11)),
    IT("Italiano", "\\1234567890'ìqwertyuiopè+asdfghjklòàù<zxcvbnm,.-", "|!\"£$%&/()=?^QWERTYUIOPé*ASDFGHJKLç°§>ZXCVBNM;:_",
        "     €         €       []         @# " + " ".repeat(11), mapOf('{' to 0x2F, '}' to 0x30));

    val keys: Map<Char, Stroke> = buildMap {
        for ((text, mods) in listOf(plain to 0, shift to MOD_SHIFT, altgr to MOD_ALTGR)) {
            check(text.length == POSITIONS.size) { "$name $mods ${text.length}" }
            text.forEachIndexed { index, char -> if (char != ' ' && char !in this) put(char, Stroke(mods, POSITIONS[index])) }
        }
        for ((char, key) in both) put(char, Stroke(MOD_ALTGR or MOD_SHIFT, key))
        put(' ', Stroke(0, 0x2C))
        put('\n', Stroke(0, 0x28))
        put('\t', Stroke(0, 0x2B))
    }

    companion object {
        fun forLocale(language: String, country: String) = when (language) {
            "fr" -> FR
            "de" -> DE
            "es" -> ES
            "it" -> IT
            "en" -> if (country in setOf("GB", "IE")) UK else US
            else -> US
        }
    }
}

private val SPACING = mapOf('^' to '\u0302', '¨' to '\u0308', '´' to '\u0301', '`' to '\u0300', '~' to '\u0303')
private val PLAIN = mapOf('’' to '\'', '‘' to '\'', '“' to '"', '”' to '"', '\u00A0' to ' ', '\u202F' to ' ', '–' to '-', '…' to '.')

/** The keys to press to write [text]. An accent the layout lacks is left out, and so is a character it cannot write at all. */
internal fun strokes(text: String, layout: KeyLayout): List<Stroke> = text.replace("\r\n", "\n").flatMap { original ->
    val char = if (original in layout.keys) original else PLAIN[original] ?: original
    layout.keys[char]?.let { return@flatMap listOf(it) }
    SPACING[char]?.let(layout.keys::get)?.let { return@flatMap listOf(it, layout.keys.getValue(' ')) }
    val parts = Normalizer.normalize(char.toString(), Normalizer.Form.NFD)
    val base = layout.keys[parts[0]] ?: return@flatMap emptyList()
    val accent = parts.getOrNull(1)?.let(layout.keys::get)
    listOfNotNull(accent, base)
}

internal class Shortcut(val mods: Int, val keys: List<Int>, val media: Int?)

/** A shortcut as the editor writes it, such as ctrl+shift+t. Null when a key is unknown. */
internal fun shortcut(combo: String, layout: KeyLayout): Shortcut? {
    var mods = 0
    val keys = mutableListOf<Int>()
    var media: Int? = null
    for (part in combo.lowercase().split('+').map(String::trim).filter(String::isNotEmpty)) {
        val mod = MODIFIERS[part]
        when {
            mod != null -> mods = mods or mod
            part in NAMED -> keys += NAMED.getValue(part)
            part in SHORTCUT_MEDIA -> media = MEDIA_USAGES[SHORTCUT_MEDIA[part]]
            // The digit row goes by position: on AZERTY it prints something else without Shift.
            part.length == 1 && part[0] in '1'..'9' -> keys += 0x1E + (part[0] - '1')
            part == "0" -> keys += 0x27
            part.length == 1 -> layout.keys[part[0]]?.let { mods = mods or it.mods; keys += it.key } ?: return null
            else -> return null
        }
    }
    return Shortcut(mods, keys.distinct().take(6), media).takeIf { mods != 0 || keys.isNotEmpty() || media != null }
}

internal fun keyReport(mods: Int, keys: List<Int>) = ByteArray(8).also { report ->
    report[0] = mods.toByte()
    keys.take(6).forEachIndexed { index, key -> report[index + 2] = key.toByte() }
}

internal fun mouseReport(buttons: Int, x: Int = 0, y: Int = 0, wheel: Int = 0, pan: Int = 0) =
    byteArrayOf(buttons.toByte(), x.toByte(), y.toByte(), wheel.toByte(), pan.toByte())

internal fun mediaReport(usage: Int) = byteArrayOf((usage and 0xFF).toByte(), (usage shr 8).toByte())

/** A long move does not fit in one report: it becomes several in the same direction. */
internal fun splitMove(x: Int, y: Int): List<Pair<Int, Int>> {
    val steps = (maxOf(kotlin.math.abs(x), kotlin.math.abs(y)) + 126) / 127
    return (1..steps).map { (x * it / steps - x * (it - 1) / steps) to (y * it / steps - y * (it - 1) / steps) }
}

/** What an on-screen keyboard changed in the word it is composing: letters to erase, then letters to write. */
internal fun typedChange(before: String, after: String): Pair<Int, String> {
    val same = before.commonPrefixWith(after).length
    return before.codePointCount(same, before.length) to after.substring(same)
}

/** Fingers on the trackpad: one moves, two scroll, a tap clicks, a tap followed by a press drags. Distances are in dp. */
internal class PadGesture(private val out: Out) {
    interface Out {
        fun move(x: Float, y: Float)
        fun scroll(x: Float, y: Float)
        fun click(button: String, hold: String)
    }

    private val fingers = mutableMapOf<Int, Pair<Float, Float>>()
    private var start = 0f to 0f
    private var since = 0L
    private var most = 0
    private var moved = false
    private var tapped = -TAP
    private var dragging = false

    fun down(id: Int, x: Float, y: Float, time: Long) {
        if (fingers.isEmpty()) {
            start = x to y
            since = time
            most = 0
            moved = false
            if (time - tapped < TAP) {
                dragging = true
                out.click("left", "down")
            }
        }
        fingers[id] = x to y
        most = maxOf(most, fingers.size)
    }

    fun move(id: Int, x: Float, y: Float) {
        val was = fingers[id] ?: return
        if (!moved && hypot(x - (if (most == 1) start.first else was.first), y - (if (most == 1) start.second else was.second)) < SLOP) return
        fingers[id] = x to y
        // The first step only leaves the dead zone, or the pointer would jump by its size.
        if (!moved) { moved = true; return }
        val dx = x - was.first
        val dy = y - was.second
        if (most > 1) out.scroll(dx / most, dy / most) else out.move(dx, dy)
    }

    fun up(id: Int, time: Long) {
        if (fingers.remove(id) == null || fingers.isNotEmpty()) return
        val tap = !moved && time - since < TAP
        tapped = -TAP
        if (dragging) {
            dragging = false
            out.click("left", "up")
            // Two quick taps are a double click.
            if (tap) return
        } else if (tap && most <= 2) {
            out.click(if (most == 2) "right" else "left", "click")
            if (most == 1) tapped = time
        }
    }

    fun cancel() {
        fingers.clear()
        if (dragging) out.click("left", "up")
        dragging = false
        tapped = -TAP
    }

    private companion object {
        const val TAP = 260L
        const val SLOP = 6f
    }
}
