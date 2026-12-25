package com.dashhub.companion

import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.res.ColorStateList
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.ImageFormat
import android.graphics.Matrix
import android.graphics.Rect
import android.graphics.SurfaceTexture
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.drawable.StateListDrawable
import android.hardware.Camera
import android.hardware.display.DisplayManager
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.Image
import android.media.ImageReader
import android.os.Build
import android.content.Context
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Size
import android.view.Gravity
import android.view.ScaleGestureDetector
import android.view.Surface
import android.view.TextureView
import android.view.WindowInsets
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import com.google.zxing.DecodeHintType
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.ResultPoint
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.decoder.Decoder
import com.google.zxing.qrcode.detector.Detector
import java.text.NumberFormat
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

private const val PATIENCE_MS = 4_000L
private const val ADVICE_MS = 9_000L
private val HINTS = mapOf(DecodeHintType.TRY_HARDER to true)

@Suppress("DEPRECATION")
class QrScanActivity : Activity() {
    private lateinit var preview: TextureView
    private lateinit var instruction: TextView
    private lateinit var zoomControls: LinearLayout
    private lateinit var zoomText: TextView
    private lateinit var zoomOut: Button
    private lateinit var zoomIn: Button
    private val worker = Executors.newSingleThreadExecutor()
    private val decoding = AtomicBoolean()
    private val handler = Handler(Looper.getMainLooper())
    private var camera: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private var request: CaptureRequest.Builder? = null
    private var reader: ImageReader? = null
    private var viewSurface: Surface? = null
    private var legacy: Camera? = null
    private var activeArea: Rect? = null
    private var nativeRatio = false
    private var front = false
    private var lastDisplayRotation = -1
    private var sensorRotation = 90
    private var outputSize: Size? = null
    private var maxZoom = 1f
    private var minZoom = 1f
    private var zoom = 1f
    private var opening = false
    private var resumed = false
    private var generation = 0
    private var lastFrame = 0L
    private var lenses = emptyList<QrLens>()
    private var lens: QrLens? = null
    private var manualZoom = false
    private var sweepStep = 0
    private var lastChange = 0L
    private var searchingSince = 0L

    private val displayListener = object : DisplayManager.DisplayListener {
        override fun onDisplayAdded(displayId: Int) = Unit
        override fun onDisplayRemoved(displayId: Int) = Unit
        override fun onDisplayChanged(displayId: Int) {
            if (preview.display?.displayId == displayId && rotation() != lastDisplayRotation) transformPreview()
        }
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun attachBaseContext(base: Context) = super.attachBaseContext(base.withAppLanguage())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        preview = TextureView(this)
        val frame = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            addView(preview, FrameLayout.LayoutParams(-1, -1))
        }
        frame.setOnApplyWindowInsetsListener { view, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            } else {
                view.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            insets
        }
        instruction = TextView(this).apply {
            setText(R.string.scan_instruction)
            setTextColor(Color.WHITE)
            textSize = 17f
            gravity = Gravity.CENTER
            setPadding(dp(20), dp(14), dp(20), dp(14))
        }
        zoomText = TextView(this).apply {
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            minWidth = dp(64)
        }
        zoomOut = scannerButton().apply {
            text = "−"
            contentDescription = getString(R.string.qr_zoom_out)
            minWidth = dp(48)
            setOnClickListener { adjustZoom(-1) }
        }
        zoomIn = scannerButton().apply {
            text = "+"
            contentDescription = getString(R.string.qr_zoom_in)
            minWidth = dp(48)
            setOnClickListener { adjustZoom(1) }
        }
        zoomControls = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            addView(zoomOut)
            addView(zoomText)
            addView(zoomIn)
        }
        val controls = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(0xe9100e13.toInt())
            addView(zoomControls, LinearLayout.LayoutParams(-1, -2))
            addView(instruction, LinearLayout.LayoutParams(-1, -2))
        }
        frame.addView(controls, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM).apply {
            bottomMargin = dp(12)
        })
        frame.addView(scannerButton().apply {
            setText(android.R.string.cancel)
            setOnClickListener { finish() }
        }, FrameLayout.LayoutParams(-2, -2, Gravity.TOP or Gravity.END).apply {
            topMargin = dp(12)
            marginEnd = dp(12)
        })
        val scale = ScaleGestureDetector(this, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
            private var requested = 1f
            override fun onScaleBegin(detector: ScaleGestureDetector): Boolean {
                requested = zoom
                manualZoom = true
                return true
            }
            override fun onScale(detector: ScaleGestureDetector): Boolean {
                requested = qrZoom(requested * detector.scaleFactor, maxZoom, minZoom)
                setZoom(requested)
                return true
            }
        }).apply { isQuickScaleEnabled = false }
        preview.setOnTouchListener { _, event -> scale.onTouchEvent(event); true }
        preview.surfaceTextureListener = object : TextureView.SurfaceTextureListener {
            override fun onSurfaceTextureAvailable(texture: SurfaceTexture, width: Int, height: Int) { startCamera() }
            override fun onSurfaceTextureSizeChanged(texture: SurfaceTexture, width: Int, height: Int) { transformPreview() }
            override fun onSurfaceTextureDestroyed(texture: SurfaceTexture): Boolean { stopCamera(); return true }
            override fun onSurfaceTextureUpdated(texture: SurfaceTexture) = Unit
        }
        setContentView(frame)
        updateZoomControls()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.CAMERA), 1)
        }
    }

    private fun focalEquivalents(info: CameraCharacteristics): List<Double> {
        val sensor = info.get(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE) ?: return emptyList()
        return (info.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS) ?: floatArrayOf()).asIterable().mapNotNull {
            equivalentFocalLength(it, sensor.width, sensor.height)
        }
    }

    private fun ranked(manager: CameraManager): List<QrLens> = rankQrLenses(manager.cameraIdList.mapNotNull { id ->
        val info = runCatching { manager.getCameraCharacteristics(id) }.getOrNull() ?: return@mapNotNull null
        val logical = Build.VERSION.SDK_INT >= 28 &&
            info.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES)?.contains(
                CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_LOGICAL_MULTI_CAMERA
            ) == true
        val physicalEquivalents = if (Build.VERSION.SDK_INT >= 28 && logical) {
            info.physicalCameraIds.flatMap { physical ->
                runCatching { focalEquivalents(manager.getCameraCharacteristics(physical)) }.getOrDefault(emptyList())
            }
        } else emptyList()
        val facing = info.get(CameraCharacteristics.LENS_FACING)
        QrLens(id, facing == CameraCharacteristics.LENS_FACING_BACK, logical, focalEquivalents(info) + physicalEquivalents)
    })

    private fun isCurrent(attempt: Int) = resumed && !isFinishing && generation == attempt && preview.isAvailable

    private fun startCamera() {
        if (!resumed || !preview.isAvailable || opening || camera != null || legacy != null ||
            ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) return
        instruction.setText(R.string.scan_instruction)
        val manager = ContextCompat.getSystemService(this, CameraManager::class.java)!!
        val choices = runCatching { ranked(manager) }.getOrDefault(emptyList())
        lenses = choices.filter { it.rear }
        manualZoom = false
        searchingSince = SystemClock.elapsedRealtime()
        open(manager, choices)
    }

    private fun open(manager: CameraManager, choices: List<QrLens>) {
        val attempt = ++generation
        opening = true
        sweepStep = 0
        lastChange = SystemClock.elapsedRealtime()
        openNext(manager, choices, 0, attempt)
    }

    /** Helps a code that is too small, too far or out of focus, unless the person zooms by hand. */
    private fun search(corners: List<Pair<Float, Float>>, width: Int, height: Int) {
        val now = SystemClock.elapsedRealtime()
        if (now - searchingSince >= ADVICE_MS) instruction.setText(R.string.scan_closer)
        if (manualZoom || opening) return
        if (corners.isNotEmpty()) {
            val closer = qrZoom(zoom * qrZoomIn(corners, width, height), maxZoom, minZoom)
            if (closer > zoom * 1.15f) {
                // The camera needs a moment to settle at its new zoom.
                if (now - lastChange < 700) return
                setZoom(closer)
                sweepStep = -1
                lastChange = now
                return
            }
        }
        if (now - lastChange < PATIENCE_MS) return
        lastChange = now
        val views = qrSweep(minZoom, maxZoom)
        if (++sweepStep < views.size) return setZoom(views[sweepStep])
        val current = lens
        val others = lenses.filter { it.id != current?.id }
        // The zoom of a logical camera already goes through all its lenses.
        if (camera == null || current == null || current.logical || others.isEmpty()) {
            sweepStep = 0
            return setZoom(1f)
        }
        val next = lenses.dropWhile { it.id != current.id }.drop(1) + lenses.takeWhile { it.id != current.id } + current
        stopCapture()
        open(ContextCompat.getSystemService(this, CameraManager::class.java)!!, next)
    }

    @SuppressLint("MissingPermission")
    private fun openNext(manager: CameraManager, choices: List<QrLens>, index: Int, attempt: Int) {
        if (!isCurrent(attempt)) return
        if (index >= choices.size) {
            openLegacy(choices, attempt)
            return
        }
        val choice = choices[index]
        val next = { openNext(manager, choices, index + 1, attempt) }
        try {
            val info = manager.getCameraCharacteristics(choice.id)
            manager.openCamera(choice.id, object : CameraDevice.StateCallback() {
                private var failed = false
                fun fail(device: CameraDevice) {
                    if (failed) return
                    failed = true
                    device.close()
                    if (!isCurrent(attempt)) return
                    stopCapture()
                    opening = true
                    updateZoomControls()
                    next()
                }

                override fun onOpened(device: CameraDevice) {
                    if (failed || !isCurrent(attempt)) { device.close(); return }
                    camera = device
                    lens = choice
                    try { configure(device, info, attempt) { fail(device) } }
                    catch (_: Exception) { fail(device) }
                }
                override fun onDisconnected(device: CameraDevice) { fail(device) }
                override fun onError(device: CameraDevice, error: Int) { fail(device) }
            }, handler)
        } catch (_: Exception) { next() }
    }

    private fun nearest(options: Array<Size>?, width: Int, height: Int): Size? = options
        ?.filter { it.width >= 320 && it.height >= 240 && it.width <= 1920 && it.height <= 1080 }
        ?.minByOrNull {
            abs(it.width.toLong() * it.height - width.toLong() * height) +
                (abs(it.width.toDouble() / it.height - width.toDouble() / height) * 90_000).toLong()
        }

    private fun configure(device: CameraDevice, info: CameraCharacteristics, attempt: Int, fallback: () -> Unit) {
        val streams = info.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: return fallback()
        // An old camera only promises small pictures next to its preview.
        val basic = info.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL) == CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL_LEGACY
        val size = nearest(streams.getOutputSizes(ImageFormat.YUV_420_888), if (basic) 640 else 1280, if (basic) 480 else 960) ?: return fallback()
        sensorRotation = info.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90
        val textureSize = preferredPreview(streams.getOutputSizes(SurfaceTexture::class.java)?.toList().orEmpty())
            ?: return fallback()
        val texture = preview.surfaceTexture ?: return fallback()
        texture.setDefaultBufferSize(textureSize.width, textureSize.height)
        val surface = Surface(texture).also { viewSurface = it }
        val frames = ImageReader.newInstance(size.width, size.height, ImageFormat.YUV_420_888, 2).also { reader = it }
        frames.setOnImageAvailableListener({ source ->
            runCatching { source.acquireLatestImage() }.getOrNull()?.use { image ->
                if (isCurrent(attempt) && reader === source && beginFrame()) {
                    try {
                        decode(imageLuma(image), image.width, image.height, attempt)
                    } catch (_: Exception) { decoding.set(false) }
                }
            }
        }, handler)
        val builder = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
            addTarget(surface)
            addTarget(frames.surface)
            val af = info.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES) ?: intArrayOf()
            when {
                CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE in af -> set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)
                CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO in af -> set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO)
            }
        }
        activeArea = info.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE)
        val ratio = if (Build.VERSION.SDK_INT >= 30 &&
            info.availableCaptureRequestKeys?.contains(CaptureRequest.CONTROL_ZOOM_RATIO) == true
        ) info.get(CameraCharacteristics.CONTROL_ZOOM_RATIO_RANGE) else null
        nativeRatio = ratio != null && ratio.upper >= ratio.lower
        minZoom = if (nativeRatio) ratio!!.lower else 1f
        maxZoom = if (nativeRatio) max(minZoom, ratio!!.upper)
            else if (activeArea != null) max(1f, info.get(CameraCharacteristics.SCALER_AVAILABLE_MAX_DIGITAL_ZOOM) ?: 1f)
            else 1f
        zoom = qrZoom(1f, maxZoom, minZoom)
        outputSize = textureSize
        transformPreview()
        device.createCaptureSession(listOf(surface, frames.surface), object : CameraCaptureSession.StateCallback() {
            override fun onConfigured(configured: CameraCaptureSession) {
                if (!isCurrent(attempt) || camera !== device) { configured.close(); return }
                session = configured
                request = builder
                try {
                    applyZoom(zoom)
                    opening = false
                    updateZoomControls()
                } catch (_: Exception) { fallback() }
            }
            override fun onConfigureFailed(configured: CameraCaptureSession) {
                configured.close()
                if (isCurrent(attempt) && camera === device) fallback()
            }
        }, handler)
    }

    private fun applyZoom(value: Float): Float {
        legacy?.let { dev ->
            val options = dev.parameters
            val ratios = options.zoomRatios.orEmpty()
            val index = ratios.indices.minByOrNull { abs(ratios[it] / 100f - value) } ?: return 1f
            options.zoom = index
            dev.parameters = options
            return ratios[index] / 100f
        }
        val builder = request ?: return zoom
        if (Build.VERSION.SDK_INT >= 30 && nativeRatio) {
            builder.set(CaptureRequest.CONTROL_ZOOM_RATIO, value)
        } else if (activeArea != null && maxZoom > 1f) {
            val sensor = activeArea!!
            val dx = ((sensor.width() - sensor.width() / value) * 0.5f).roundToInt()
            val dy = ((sensor.height() - sensor.height() / value) * 0.5f).roundToInt()
            builder.set(CaptureRequest.SCALER_CROP_REGION, Rect(sensor.left + dx, sensor.top + dy, sensor.right - dx, sensor.bottom - dy))
        }
        session?.setRepeatingRequest(builder.build(), null, handler)
        return value
    }

    private fun adjustZoom(direction: Int) {
        manualZoom = true
        val discrete = legacy?.let { dev ->
            runCatching { dev.parameters.zoomRatios.orEmpty().map { it / 100f } }.getOrNull()
        }
        val value = if (direction > 0) discrete?.firstOrNull { it > zoom } else discrete?.lastOrNull { it < zoom }
        setZoom(value ?: zoom + direction * 0.25f)
    }

    private fun setZoom(value: Float) {
        if (opening || maxZoom <= minZoom || (request == null && legacy == null)) return
        runCatching { applyZoom(qrZoom(value, maxZoom, minZoom)) }.onSuccess { zoom = it }
        updateZoomControls()
    }

    private fun updateZoomControls() {
        zoomControls.visibility = if (!opening && maxZoom > minZoom) android.view.View.VISIBLE else android.view.View.GONE
        val n = NumberFormat.getNumberInstance().apply { maximumFractionDigits = 2 }.format(zoom)
        zoomText.text = "$n×"
        zoomText.contentDescription = getString(R.string.qr_camera_zoom, n)
        zoomOut.isEnabled = zoom > minZoom + 0.01f
        zoomIn.isEnabled = zoom < maxZoom - 0.01f
    }

    private fun beginFrame(): Boolean {
        val now = SystemClock.elapsedRealtime()
        if (now - lastFrame < 240 || !decoding.compareAndSet(false, true)) return false
        lastFrame = now
        return true
    }

    private fun imageLuma(image: Image): ByteArray {
        val plane = image.planes[0]
        val buffer = plane.buffer
        val base = buffer.position()
        val width = image.width
        val out = ByteArray(width * image.height)
        for (row in 0 until image.height) {
            val offset = base + row * plane.rowStride
            if (plane.pixelStride == 1) {
                buffer.position(offset)
                buffer.get(out, row * width, width)
            } else for (col in 0 until width) {
                out[row * width + col] = buffer.get(offset + col * plane.pixelStride)
            }
        }
        return out
    }

    private fun decode(luma: ByteArray, width: Int, height: Int, attempt: Int) {
        worker.execute {
            var corners = emptyList<Pair<Float, Float>>()
            val payload = runCatching {
                val image = PlanarYUVLuminanceSource(luma, width, height, 0, 0, width, height, false)
                val code = Detector(HybridBinarizer(image).blackMatrix).detect(HINTS)
                corners = code.points.map { point: ResultPoint -> point.x to point.y }
                Decoder().decode(code.bits, HINTS).text
            }.getOrNull()
            runOnUiThread {
                decoding.set(false)
                if (!isCurrent(attempt)) return@runOnUiThread
                if (payload == null) return@runOnUiThread search(corners, width, height)
                lastChange = SystemClock.elapsedRealtime()
                searchingSince = lastChange
                if (pairingLink(payload) == null) {
                    instruction.setText(if (isDownloadLink(payload)) R.string.scan_download_code else R.string.scan_wrong_code)
                    return@runOnUiThread
                }
                setResult(RESULT_OK, Intent().putExtra("qr", payload))
                finish()
            }
        }
    }

    private fun rotation(): Int = when ((preview.display ?: windowManager.defaultDisplay).rotation) {
        Surface.ROTATION_90 -> 90
        Surface.ROTATION_180 -> 180
        Surface.ROTATION_270 -> 270
        else -> 0
    }

    private fun preferredPreview(sizes: List<Size>, maxLong: Int = 1920, maxShort: Int = 1080): Size? =
        qrPreferredPreview(
            sizes.map { QrFrameSize(it.width, it.height) },
            QrFrameSize(preview.width.coerceAtLeast(1), preview.height.coerceAtLeast(1)),
            sensorRotation, rotation(), maxLong, maxShort
        )?.let { Size(it.width, it.height) }

    private fun transformPreview() {
        val size = outputSize ?: return
        val w = preview.width
        val h = preview.height
        if (w <= 0 || h <= 0) return
        val rotation = rotation()
        lastDisplayRotation = rotation
        val oldCamera = legacy
        val transform = if (oldCamera != null) {
            val angle = if (front) (720 - sensorRotation - rotation) % 360
                else (360 + sensorRotation - rotation) % 360
            runCatching { oldCamera.setDisplayOrientation(angle) }
            val oriented = QrFrameSize(size.width, size.height).oriented(angle)
            qrPreviewTransform(oriented, QrFrameSize(w, h), 0, 0)
        } else {
            // TextureView already receives the Camera2 buffer in the sensor's natural orientation.
            qrPreviewTransform(QrFrameSize(size.width, size.height), QrFrameSize(w, h), sensorRotation, rotation)
        }
        preview.setTransform(Matrix().apply {
            setScale(transform.scaleX, transform.scaleY, w / 2f, h / 2f)
            postRotate(transform.rotation.toFloat(), w / 2f, h / 2f)
        })
    }

    private fun openLegacy(choices: List<QrLens>, attempt: Int) {
        val texture = preview.surfaceTexture ?: return
        val total = runCatching { Camera.getNumberOfCameras() }.getOrDefault(0)
        val ids = ((choices.mapNotNull { it.id.toIntOrNull()?.takeIf { id -> id in 0 until total } }) +
            (0 until total).sortedBy { id ->
                val info = Camera.CameraInfo()
                runCatching { Camera.getCameraInfo(id, info) }.isFailure || info.facing != Camera.CameraInfo.CAMERA_FACING_BACK
            }).distinct()
        for (id in ids) {
            try {
                val info = Camera.CameraInfo().also { Camera.getCameraInfo(id, it) }
                val dev = Camera.open(id).also { legacy = it }
                val options = dev.parameters
                front = info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT
                sensorRotation = info.orientation
                val size = preferredPreview(options.supportedPreviewSizes.orEmpty().map { Size(it.width, it.height) }, 1280, 720)
                if (size != null) options.setPreviewSize(size.width, size.height)
                if (ImageFormat.NV21 in options.supportedPreviewFormats.orEmpty()) options.previewFormat = ImageFormat.NV21
                if (Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE in options.supportedFocusModes.orEmpty()) {
                    options.focusMode = Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE
                }
                if (options.isZoomSupported) options.zoom = 0
                dev.parameters = options
                val actual = dev.parameters.previewSize
                minZoom = 1f
                maxZoom = if (options.isZoomSupported) max(1f, (options.zoomRatios?.lastOrNull() ?: 100) / 100f) else 1f
                zoom = 1f
                outputSize = Size(actual.width, actual.height)
                texture.setDefaultBufferSize(actual.width, actual.height)
                dev.setPreviewTexture(texture)
                transformPreview()
                dev.setPreviewCallback { data, source ->
                    if (data != null && legacy === source && isCurrent(attempt) &&
                        data.size >= actual.width * actual.height && beginFrame()) {
                        decode(data.copyOf(actual.width * actual.height), actual.width, actual.height, attempt)
                    }
                }
                dev.startPreview()
                opening = false
                updateZoomControls()
                return
            } catch (_: Exception) { stopCapture() }
        }
        opening = false
        updateZoomControls()
        instruction.setText(R.string.scan_camera_error)
    }

    private fun stopCapture() {
        request = null
        session?.let { runCatching { it.close() } }
        session = null
        camera?.let { runCatching { it.close() } }
        camera = null
        reader?.let { runCatching { it.close() } }
        reader = null
        viewSurface?.release()
        viewSurface = null
        legacy?.let {
            runCatching { it.setPreviewCallback(null) }
            runCatching { it.stopPreview() }
            runCatching { it.release() }
        }
        legacy = null
        maxZoom = 1f
        minZoom = 1f
        outputSize = null
    }

    private fun stopCamera() {
        generation++
        stopCapture()
        opening = false
        updateZoomControls()
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        if (code != 1) return
        if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) startCamera()
        else instruction.setText(R.string.scan_permission)
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        ContextCompat.getSystemService(this, DisplayManager::class.java)!!.registerDisplayListener(displayListener, handler)
        startCamera()
    }

    override fun onPause() {
        resumed = false
        ContextCompat.getSystemService(this, DisplayManager::class.java)!!.unregisterDisplayListener(displayListener)
        stopCamera()
        super.onPause()
    }
    override fun onDestroy() { worker.shutdownNow(); super.onDestroy() }

    private fun scannerButton() = Button(this).apply {
        isAllCaps = false
        minimumWidth = dp(48)
        minimumHeight = dp(48)
        minWidth = dp(48)
        minHeight = dp(48)
        setPadding(dp(14), 0, dp(14), 0)
        val states = arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf())
        setTextColor(ColorStateList(states, intArrayOf(0xff988c91.toInt(), 0xfff7e7e4.toInt())))
        fun shape(color: Int, line: Int) = GradientDrawable().apply {
            cornerRadius = dp(10).toFloat()
            setColor(color)
            setStroke(dp(1), line)
        }
        val fill = StateListDrawable().apply {
            addState(intArrayOf(-android.R.attr.state_enabled), shape(0xff1a171e.toInt(), 0xff302833.toInt()))
            addState(intArrayOf(android.R.attr.state_focused), shape(0xff321e28.toInt(), 0xffe57175.toInt()))
            addState(intArrayOf(), shape(0xff25212a.toInt(), 0xff514553.toInt()))
        }
        backgroundTintList = null
        background = RippleDrawable(ColorStateList.valueOf(0x33e57175), fill, null)
        elevation = 0f
        stateListAnimator = null
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()
}
