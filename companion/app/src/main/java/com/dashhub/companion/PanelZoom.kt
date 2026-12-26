package com.dashhub.companion

import android.view.View
import android.webkit.WebView
import java.util.Locale

internal val ZOOM_LEVELS = intArrayOf(80, 90, 100, 110, 125, 150, 175, 200)

internal fun zoomLevel(value: Int) = if (value in ZOOM_LEVELS) value else 100

// The WebView lays out in Android dp, so a screen whose density is low for its size shows everything small.
// A fixed viewport width makes the page lay out narrower or wider and scale back to the screen's width.
internal fun zoomViewport(widthDp: Float, percent: Int): String? {
    if (percent == 100 || widthDp <= 0f) return null
    val scale = percent / 100.0
    val width = Math.floor(widthDp / scale * 100) / 100
    val s = String.format(Locale.ROOT, "%.2f", scale)
    return String.format(Locale.ROOT, "width=%.2f, initial-scale=%s, minimum-scale=%s, maximum-scale=%s, user-scalable=no", width, s, s, s)
}

// The page draws under the camera hole and keeps its tiles clear of it, so it needs to know where the hole is.
internal fun cutoutScript(sides: IntArray, density: Float, percent: Int): String =
    "(function(s){" + "ltrb".mapIndexed { i, side ->
        val px = String.format(Locale.ROOT, "%.1f", sides[i] / density / (percent / 100f))
        "s.setProperty('--safe-$side','${px}px');"
    }.joinToString("") + "})(document.documentElement.style)"

internal fun zoomScript(viewport: String?): String =
    "(function(c){var m=document.querySelector('meta[name=viewport]');" +
        "if(c===null&&!(m&&m.hasAttribute('data-companion')))return;" +
        "if(!m){m=document.createElement('meta');m.name='viewport';document.head.appendChild(m);}" +
        "if(!m.hasAttribute('data-companion'))m.setAttribute('data-companion',m.content);" +
        "m.content=c===null?m.getAttribute('data-companion'):c;})(" + (viewport?.let { "'$it'" } ?: "null") + ")"

internal object PanelZoom : View.OnLayoutChangeListener {
    fun set(view: WebView, percent: Int) {
        val level = zoomLevel(percent)
        val changed = view.getTag(R.id.panel_zoom) != level
        view.setTag(R.id.panel_zoom, level)
        view.addOnLayoutChangeListener(this)
        if (level != 100) view.settings.useWideViewPort = true
        if (changed) apply(view)
        if (level == 100) view.settings.useWideViewPort = false
    }

    // What a camera hole takes from each side of the page, in pixels: left, top, right, bottom.
    fun setCutout(view: WebView, sides: IntArray) {
        if (sides.contentEquals(view.getTag(R.id.panel_cutout) as? IntArray)) return
        view.setTag(R.id.panel_cutout, sides)
        apply(view)
    }

    fun apply(view: WebView) {
        val level = view.getTag(R.id.panel_zoom) as? Int ?: return
        if (view.width == 0) return
        (view.getTag(R.id.panel_cutout) as? IntArray)?.let {
            view.evaluateJavascript(cutoutScript(it, view.resources.displayMetrics.density, level), null)
        }
        view.evaluateJavascript(zoomScript(zoomViewport(view.width / view.resources.displayMetrics.density, level)), null)
    }

    override fun onLayoutChange(v: View, left: Int, top: Int, right: Int, bottom: Int,
                                oldLeft: Int, oldTop: Int, oldRight: Int, oldBottom: Int) {
        if (right - left != oldRight - oldLeft) apply(v as WebView)
    }
}
