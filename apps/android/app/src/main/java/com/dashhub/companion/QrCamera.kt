package com.dashhub.companion

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.ln

internal data class QrLens(val id: String, val rear: Boolean, val logical: Boolean, val equivalents: List<Double>)

internal fun equivalentFocalLength(focal: Float, width: Float, height: Float): Double? {
    if (!focal.isFinite() || !width.isFinite() || !height.isFinite() || focal <= 0f || width <= 0f || height <= 0f) return null
    return focal * 43.27 / hypot(width.toDouble(), height.toDouble())
}

internal fun rankQrLenses(lenses: List<QrLens>): List<QrLens> {
    fun distance(lens: QrLens): Double? = lens.equivalents.asSequence()
        .filter { it.isFinite() && it > 0 }
        .map { abs(ln(it / 25.0)) }
        .minOrNull()

    fun group(lens: QrLens): Int {
        val standard = lens.equivalents.any { it in 21.0..34.0 }
        return when {
            standard && lens.logical -> 0
            standard -> 1
            lens.logical && distance(lens) == null -> 2
            distance(lens) == null -> 3
            else -> 4
        }
    }

    return lenses.sortedWith(compareBy<QrLens>({ !it.rear }, { group(it) }, { distance(it) ?: Double.MAX_VALUE }))
}

internal fun qrZoom(value: Float, maximum: Float, minimum: Float = 1f): Float {
    val lower = if (minimum.isFinite()) minimum.coerceAtLeast(0.1f) else 1f
    val upper = if (maximum.isFinite()) maximum.coerceAtLeast(lower) else lower
    return (if (value.isFinite()) value else 1f).coerceIn(lower, upper)
}

/** How much closer to zoom on a code that was found but not read, given its corners in the picture. 1 when it would leave the frame. */
internal fun qrZoomIn(corners: List<Pair<Float, Float>>, width: Int, height: Int): Float {
    val reach = corners.maxOfOrNull { (x, y) -> 2 * maxOf(abs(x / width - 0.5f), abs(y / height - 0.5f)) } ?: return 1f
    return if (reach <= 0f) 1f else (0.75f / reach).coerceIn(1f, 3f)
}

/** The views to try while no code is found. On a phone with several lenses, the zoom goes through the telephoto and the ultra-wide. */
internal fun qrSweep(minimum: Float, maximum: Float): List<Float> =
    listOfNotNull(1f, 2f.takeIf { it <= maximum }, minimum.takeIf { it < 0.9f })

internal data class QrFrameSize(val width: Int, val height: Int) {
    val area get() = width.toLong() * height
    fun oriented(degrees: Int) = if (degrees % 180 == 0) this else QrFrameSize(height, width)
}

internal data class QrPreviewTransform(val rotation: Int, val scaleX: Float, val scaleY: Float)

internal fun qrPreviewTransform(
    buffer: QrFrameSize, view: QrFrameSize, sensorRotation: Int, displayRotation: Int
): QrPreviewTransform {
    val natural = buffer.oriented(sensorRotation)
    val visible = natural.oriented(displayRotation)
    val fill = maxOf(view.width.toFloat() / visible.width, view.height.toFloat() / visible.height)
    return QrPreviewTransform(
        -displayRotation, natural.width * fill / view.width, natural.height * fill / view.height
    )
}

internal fun qrPreferredPreview(
    sizes: List<QrFrameSize>, view: QrFrameSize, sensorRotation: Int, displayRotation: Int,
    maxLong: Int = 1920, maxShort: Int = 1080
): QrFrameSize? {
    val usable = sizes.filter { it.width > 0 && it.height > 0 }
    val bounded = usable.filter { maxOf(it.width, it.height) <= maxLong && minOf(it.width, it.height) <= maxShort }
    if (bounded.isEmpty()) return usable.minByOrNull { it.area }
    val idealArea = minOf(view.area, maxLong.toLong() * maxShort).coerceAtLeast(640L * 480)
    val viewRatio = view.width.toDouble() / view.height
    return bounded.minByOrNull {
        val oriented = it.oriented(sensorRotation + displayRotation)
        abs(ln(oriented.width.toDouble() / oriented.height / viewRatio)) +
            0.3 * ln(idealArea.toDouble() / it.area).coerceAtLeast(0.0) -
            0.01 * ln(it.area.toDouble())
    }
}
