package com.dashhub.companion

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.hardware.Camera
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.widget.Button
import android.widget.FrameLayout
import android.widget.TextView
import com.google.zxing.BinaryBitmap
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

@Suppress("DEPRECATION")
class QrScanActivity : Activity() {
    private lateinit var preview: SurfaceView
    private lateinit var instruction: TextView
    private val worker = Executors.newSingleThreadExecutor()
    private val decoding = AtomicBoolean()
    private var camera: Camera? = null
    private var resumed = false
    private var lastFrame = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        preview = SurfaceView(this)
        val frame = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            addView(preview, FrameLayout.LayoutParams(-1, -1))
        }
        instruction = TextView(this).apply {
            setText(R.string.scan_instruction)
            setTextColor(Color.WHITE)
            textSize = 17f
            gravity = Gravity.CENTER
            setPadding(dp(20), dp(14), dp(20), dp(14))
            setBackgroundColor(0xe9100e13.toInt())
        }
        frame.addView(instruction, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM).apply {
            bottomMargin = dp(26)
        })
        frame.addView(Button(this).apply {
            setText(android.R.string.cancel)
            setOnClickListener { finish() }
        }, FrameLayout.LayoutParams(-2, -2, Gravity.TOP or Gravity.END).apply {
            topMargin = dp(32)
            marginEnd = dp(12)
        })
        setContentView(frame)
        preview.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(holder: SurfaceHolder) { startCamera() }
            override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) = Unit
            override fun surfaceDestroyed(holder: SurfaceHolder) { stopCamera() }
        })
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.CAMERA), 1)
        }
    }

    private fun startCamera() {
        if (!resumed || !preview.holder.surface.isValid || camera != null ||
            checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) return
        val candidate = Camera.CameraInfo()
        val id = (0 until Camera.getNumberOfCameras()).firstOrNull {
            Camera.getCameraInfo(it, candidate)
            candidate.facing == Camera.CameraInfo.CAMERA_FACING_BACK
        } ?: (0 until Camera.getNumberOfCameras()).firstOrNull()
        if (id == null) {
            instruction.setText(R.string.scan_camera_error)
            return
        }
        try {
            Camera.getCameraInfo(id, candidate)
            val dev = Camera.open(id)
            camera = dev
            val rotation = when (windowManager.defaultDisplay.rotation) {
                Surface.ROTATION_90 -> 90
                Surface.ROTATION_180 -> 180
                Surface.ROTATION_270 -> 270
                else -> 0
            }
            val angle = if (candidate.facing == Camera.CameraInfo.CAMERA_FACING_FRONT)
                (360 - (candidate.orientation + rotation) % 360) % 360
                else (candidate.orientation - rotation + 360) % 360
            dev.setDisplayOrientation(angle)
            val options = dev.parameters
            val size = options.supportedPreviewSizes.orEmpty().minByOrNull {
                kotlin.math.abs(it.width * it.height - 640 * 480)
            }
            if (size != null) options.setPreviewSize(size.width, size.height)
            if (Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE in options.supportedFocusModes.orEmpty()) {
                options.focusMode = Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE
            }
            dev.parameters = options
            val actual = dev.parameters.previewSize
            dev.setPreviewDisplay(preview.holder)
            dev.setPreviewCallback { data, _ ->
                val now = SystemClock.elapsedRealtime()
                if (data == null || now - lastFrame < 240 || !decoding.compareAndSet(false, true)) return@setPreviewCallback
                lastFrame = now
                val frame = data.copyOf()
                worker.execute {
                    val payload = runCatching {
                        val image = PlanarYUVLuminanceSource(frame, actual.width, actual.height, 0, 0, actual.width, actual.height, false)
                        QRCodeReader().decode(BinaryBitmap(HybridBinarizer(image))).text
                    }.getOrNull()
                    runOnUiThread {
                        decoding.set(false)
                        if (!resumed || isFinishing || payload == null) return@runOnUiThread
                        if (pairingLink(payload) == null) {
                            instruction.setText(R.string.scan_wrong_code)
                            return@runOnUiThread
                        }
                        setResult(RESULT_OK, Intent().putExtra("qr", payload))
                        finish()
                    }
                }
            }
            dev.startPreview()
        } catch (_: Exception) {
            stopCamera()
            instruction.setText(R.string.scan_camera_error)
        }
    }

    private fun stopCamera() {
        camera?.let {
            runCatching { it.setPreviewCallback(null) }
            runCatching { it.stopPreview() }
            runCatching { it.release() }
        }
        camera = null
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        if (code != 1) return
        if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) startCamera()
        else instruction.setText(R.string.scan_permission)
    }

    override fun onResume() { super.onResume(); resumed = true; startCamera() }
    override fun onPause() { resumed = false; stopCamera(); super.onPause() }
    override fun onDestroy() { worker.shutdownNow(); super.onDestroy() }

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()
}
