package com.dashhub.companion

import android.app.Activity
import android.app.ActivityManager
import android.content.Context
import android.content.BroadcastReceiver
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Color
import android.graphics.Typeface
import android.net.http.SslError
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.widget.TextViewCompat
import com.google.android.material.button.MaterialButton
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors
import com.google.android.material.R as M

class PanelActivity : Activity() {
    private lateinit var panel: WebView
    private lateinit var root: FrameLayout
    private lateinit var idle: FrameLayout
    private lateinit var clock: TextView
    private lateinit var connection: LinearLayout
    private lateinit var connectionHint: TextView
    private lateinit var retryButton: MaterialButton
    private lateinit var address: URI
    private lateinit var resumeUrl: String
    private val handler = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val syncWorker = Executors.newSingleThreadExecutor()
    private val storage by lazy { PanelPreferences(this) }
    private var prefs = org.json.JSONObject()
    private val device by lazy { DeviceState(this) }
    private var usbTicket: String? = null
    private var usbManagement: CompanionSession? = null
    private var usbAck = -1L
    private var syncFailed = false
    private var panelPhase = ""
    private var syncPhase = ""
    private val wifiActions by lazy { ActionReceipts().apply { storage.lastAction()?.let(::restore) } }
    private var shift = 0
    private var active = false
    private var connected = false
    private var loaded = false
    private var shouldReload = false
    private var waitingAccess = false
    private var usbExpired = false
    private var dimReason = ""
    private var lastTouch = 0L
    private var retries = 0
    private var probeGeneration = 0
    private var probeRound = 0
    private var powerRegistered = false
    private var usbSession = false
    private var pinPrompted = false
    private var suppressUntil = 0L
    private var swallowWakeGesture = false
    private var synced = false
    private val health by lazy { BatteryHealth.get(this) }
    private val cooling = CoolingPolicy()
    private val chargeStore by lazy { ChargeControlStore(this) }
    private val chargeController by lazy { ShellyChargeController(chargeStore) }
    private val chargeWorker = Executors.newSingleThreadExecutor()
    private val chargeBusy = java.util.concurrent.atomic.AtomicBoolean(false)
    private var lastChargeCheck = -60_000L
    private var thermalStage = 0
    private var thermalObserver: SystemThermalObserver? = null
    private var highChargeNoticeShown = false
    private lateinit var heatNotice: TextView
    private var timersPaused = false
    private val updates by lazy { CompanionUpdates.get(this) }
    private var shownUpdate = 0L

    private val updateTick = object : Runnable {
        override fun run() {
            if (!active) return
            updates.check {
                val release = updates.result?.getOrNull()
                if (active && dimReason.isEmpty() && release != null && release.versionCode != shownUpdate) {
                    shownUpdate = release.versionCode
                    android.widget.Toast.makeText(this@PanelActivity,
                        getString(R.string.update_panel_notice, release.versionName), android.widget.Toast.LENGTH_LONG).show()
                }
            }
            handler.postDelayed(this, 60 * 60_000L)
        }
    }

    private val power = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = refreshBatteryGuard()
    }

    override fun attachBaseContext(base: Context) = super.attachBaseContext(base.withAppLanguage())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = storage.read()
        val initialUrl = intent.getStringExtra(PANEL_URL).orEmpty()
        val resuming = if (intent.getBooleanExtra(RESTORE_USB, false)) LiveUsbPanel.url else null
        val usbUrl = usbScreenUrl(initialUrl)
        // Restored after process death: its one-shot USB link and ticket are spent, so go back to the app.
        if (savedInstanceState != null && usbUrl != null && LiveUsbPanel.url == null) {
            startActivity(Intent(this, MainActivity::class.java))
            finish()
            return
        }
        usbSession = usbUrl != null || resuming != null
        val startUrl = resuming ?: usbUrl ?: lanScreenUrl(initialUrl)
        val startAddress = startUrl?.let(::parseHttp)
        if (startAddress == null) {
            finish()
            return
        }
        address = startAddress
        reportPanel("connecting")
        resumeUrl = companionDashboardUrl(address)
        if (usbSession) {
            if (resuming != null) {
                usbManagement = LiveUsbPanel.management
                usbAck = LiveUsbPanel.ack
            }
            usbTicket = intent.getStringExtra(COMPANION_TICKET)
                ?.takeIf { it.matches(Regex("[A-Za-z0-9_-]{20,128}")) }
            intent.removeExtra(PANEL_URL)
            intent.removeExtra(COMPANION_TICKET)
            intent.putExtra(RESTORE_USB, true)
            // Cookies ignore the port: drop the old USB session so a link to another local port can't receive it.
            if (usbUrl != null) CookieManager.getInstance().apply {
                setCookie("http://127.0.0.1", "dashhub_usb=; Max-Age=0; Path=/")
                flush()
            }
        }
        window.setBackgroundDrawableResource(android.R.color.black)
        if (Build.VERSION.SDK_INT >= 30) window.setDecorFitsSystemWindows(false)
        root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        setContentView(root)
        panel = createPanel()
        root.addView(panel, FrameLayout.LayoutParams(-1, -1))
        connection = connectionNotice()
        root.addView(connection, FrameLayout.LayoutParams(-1, -1))
        root.setOnApplyWindowInsetsListener { _, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val mask = if (prefs.optBoolean("fullScreen")) WindowInsets.Type.displayCutout()
                    else WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout()
                val safe = insets.getInsets(mask)
                root.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            }
            insets
        }
        clock = TextView(this).apply {
            textSize = 31f
            typeface = Typeface.create("sans-serif-light", Typeface.NORMAL)
            setTextColor(Color.rgb(174, 160, 164))
        }
        idle = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            visibility = View.GONE
            contentDescription = getString(R.string.wake_display)
            isClickable = true
            isFocusable = true
            setOnClickListener { wake() }
            addView(clock, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        }
        heatNotice = TextView(this).apply {
            setText(R.string.thermal_critical_notice)
            setTextColor(Color.WHITE)
            textSize = 17f
            gravity = Gravity.CENTER
            setPadding(dp(24), dp(24), dp(24), dp(24))
            visibility = View.GONE
        }
        idle.addView(heatNotice, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER))
        root.addView(idle, FrameLayout.LayoutParams(-1, -1))
        applyImmersive()
        setBrightness(false)
        panel.loadUrl(if (usbSession) startUrl else resumeUrl)
    }

    @Suppress("SetJavaScriptEnabled")
    private fun createPanel(): WebView = WebView(this).apply {
        setBackgroundColor(Color.BLACK)
        settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            javaScriptCanOpenWindowsAutomatically = false
            setSupportMultipleWindows(false)
        }
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(this, false)
        webChromeClient = WebChromeClient()
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
                val next = parseHttp(request.url.toString()) ?: return true
                if (!sameOrigin(address, next)) return true
                if (next.rawPath == "/_companion/settings" && next.rawQuery == null && request.method == "GET") {
                    openSettings()
                    return true
                }
                return next.rawPath != "/"
            }

            override fun onPageFinished(view: WebView, url: String) {
                val current = parseHttp(url) ?: return
                if (!sameOrigin(address, current) || shouldReload || current.rawQuery.orEmpty().startsWith("usb=")) return
                loaded = true
                connected = true
                reportPanel(if (waitingAccess) "waiting for screen access" else "dashboard loaded")
                connection.visibility = View.GONE
                if (usbSession) {
                    LiveUsbPanel.url = resumeUrl
                    view.clearHistory()
                }
                CookieManager.getInstance().flush()
                if (!waitingAccess) applyScreenPin()
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) {
                    reportPanel("WebView connection failed")
                    markDisconnected()
                }
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, error: WebResourceResponse) {
                if (!request.isForMainFrame) return
                if (!usbSession && error.statusCode == 403) {
                    waitingAccess = true
                    reportPanel("waiting for screen access")
                } else if (usbSession && error.statusCode in setOf(401, 403)) {
                    expireUsbSession()
                } else if (error.statusCode >= 500) {
                    reportPanel("PC responded with an error")
                    markDisconnected()
                }
            }

            override fun onReceivedSslError(view: WebView, callback: SslErrorHandler, error: SslError) {
                callback.cancel()
                if (parseHttp(error.url)?.let { sameOrigin(address, it) } == true) {
                    reportPanel("invalid TLS certificate")
                    markDisconnected()
                }
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                reportPanel("WebView renderer restarted")
                if (timersPaused) { view.resumeTimers(); timersPaused = false }
                loaded = false
                root.removeView(view)
                view.destroy()
                panel = createPanel()
                root.addView(panel, 0, FrameLayout.LayoutParams(-1, -1))
                markDisconnected()
                return true
            }
        }
    }

    private fun connectionNotice() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER
        setPadding(dp(24), dp(24), dp(24), dp(24))
        setBackgroundColor(Color.rgb(16, 14, 19))
        addView(TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_HeadlineSmall)
            text = getString(R.string.waiting_for_pc)
            setTextColor(Color.rgb(241, 231, 228))
            gravity = Gravity.CENTER
        })
        connectionHint = TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_BodyLarge)
            text = getString(if (usbSession) R.string.waiting_usb else R.string.waiting_lan)
            setTextColor(Color.rgb(191, 179, 185))
            gravity = Gravity.CENTER
            maxWidth = dp(420)
            setPadding(0, dp(8), 0, dp(20))
        }
        addView(connectionHint)
        retryButton = MaterialButton(context).apply {
            text = getString(R.string.try_again)
            setOnClickListener {
                wake()
                reloadPanel()
            }
        }
        addView(retryButton)
        addView(MaterialButton(context, null, M.attr.materialButtonTonalStyle).apply {
            setText(R.string.device_settings)
            setOnClickListener { openSettings() }
        }, LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(4) })
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()

    @Suppress("DEPRECATION")
    private fun applyImmersive() {
        val full = prefs.optBoolean("fullScreen")
        if (Build.VERSION.SDK_INT >= 30) {
            val control = window.insetsController ?: return
            control.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            if (full) control.hide(WindowInsets.Type.systemBars()) else control.show(WindowInsets.Type.systemBars())
        } else {
            window.decorView.systemUiVisibility = if (full)
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            else 0
        }
    }

    private fun applyScreenPin() {
        if (!prefs.optBoolean("pinScreen") || !active || !loaded || pinPrompted) return
        val manager = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        if (manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_NONE) {
            pinPrompted = true
            runCatching { startLockTask() }
        }
    }

    private fun unpin() {
        val manager = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        if (manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_PINNED) runCatching { stopLockTask() }
        pinPrompted = false
    }

    private fun openSettings() {
        unpin()
        startActivity(Intent(this, MainActivity::class.java).setAction(SETTINGS_ACTION))
        finish()
    }

    private fun applyAwake(reading: BatteryReading = health.read()) {
        val letSleep = thermalStage >= 3 ||
            (dimReason == "offline" && prefs.optBoolean("sleepOffline")) ||
            (dimReason == "idle" && prefs.optBoolean("sleepIdle"))
        val hold = !letSleep && holdScreen(prefs.optString("awake"), reading.plugged == true, reading.level,
            prefs.optBoolean("batteryProtection"), prefs.optInt("batteryFloor"))
        if (hold) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun setBrightness(dim: Boolean) {
        val preference = if (dim) prefs.optInt("idleBrightness") else prefs.optInt("activeBrightness")
        val cap = when (thermalStage) { 3 -> 5; 2 -> 20; 1 -> 40; else -> 100 }
        val target = minOf(preference, cap) / 100f
        if (window.attributes.screenBrightness != target)
            window.attributes = window.attributes.apply { screenBrightness = target }
    }

    // Only the foreground Companion owns a running WebView. Restore process-wide timers
    // before leaving this activity, so another panel cannot inherit a paused engine.
    private fun pausePanelWork() {
        if (!::panel.isInitialized || timersPaused || !loaded) return
        panel.onPause()
        panel.pauseTimers()
        timersPaused = true
    }

    private fun resumePanelWork() {
        if (!::panel.isInitialized || !timersPaused) return
        panel.resumeTimers()
        panel.onResume()
        timersPaused = false
    }

    private fun refreshBatteryGuard() {
        if (!active || !::heatNotice.isInitialized) return
        val reading = health.read()
        val history = health.observe(reading)
        if (!highChargeNoticeShown && reading.plugged == true && (reading.level ?: 0) >= 95 && history.optInt("above90Samples") >= 12) {
            highChargeNoticeShown = true
            android.widget.Toast.makeText(this, R.string.battery_high_charge_notice, android.widget.Toast.LENGTH_LONG).show()
        }
        val now = SystemClock.elapsedRealtime()
        val chargeConfig = chargeStore.read()
        if (chargeConfig != null && (now - lastChargeCheck >= 60_000L ||
                reading.level?.let { it <= chargeConfig.low } == true && now - lastChargeCheck >= 15_000L) &&
            chargeBusy.compareAndSet(false, true)) {
            lastChargeCheck = now
            chargeWorker.execute { try { chargeController.tick(reading) } finally { chargeBusy.set(false) } }
        }
        val level = cooling.update(reading.temperatureDeciC, reading.thermalStatus, SystemClock.elapsedRealtime())
        val next = if (level >= 3 || prefs.optBoolean("thermalProtection", true)) level else 0
        if (next != thermalStage) {
            val previous = thermalStage
            thermalStage = next
            if (next >= 3) dim("thermal")
            else if (previous >= 3 && dimReason == "thermal") wake()
            if (next == 2) android.widget.Toast.makeText(this, R.string.thermal_hot_notice, android.widget.Toast.LENGTH_LONG).show()
            setBrightness(dimReason.isNotEmpty())
        }
        if (thermalStage >= 3 && dimReason != "thermal") dim("thermal")
        applyAwake(reading)
    }

    private val batteryTick = object : Runnable {
        override fun run() {
            if (!active) return
            refreshBatteryGuard()
            if (dimReason.isNotEmpty()) pausePanelWork()
            handler.postDelayed(this, 15_000)
        }
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_DOWN) {
            lastTouch = SystemClock.elapsedRealtime()
            if (dimReason.isNotEmpty()) {
                swallowWakeGesture = true
                wake()
            }
        }
        if (swallowWakeGesture) {
            if (event.actionMasked == MotionEvent.ACTION_UP || event.actionMasked == MotionEvent.ACTION_CANCEL)
                swallowWakeGesture = false
            return true
        }
        return super.dispatchTouchEvent(event)
    }

    private fun wake() {
        if (thermalStage >= 3) return
        resumePanelWork()
        heatNotice.visibility = View.GONE
        lastTouch = SystemClock.elapsedRealtime()
        suppressUntil = lastTouch + 15_000
        dimReason = ""
        idle.visibility = View.GONE
        if (!connected && retries >= 2) connection.visibility = View.VISIBLE
        setBrightness(false)
        applyAwake()
    }

    private fun dim(reason: String) {
        dimReason = if (thermalStage >= 3) "thermal" else reason
        heatNotice.visibility = if (dimReason == "thermal") View.VISIBLE else View.GONE
        refreshClock()
        idle.visibility = View.VISIBLE
        pausePanelWork()
        setBrightness(true)
        applyAwake()
    }

    private fun refreshClock() {
        val showClock = dimReason != "thermal" && prefs.optString("idleStyle") == "clock"
        clock.visibility = if (showClock) View.VISIBLE else View.GONE
        if (!showClock) return
        val slot = if (prefs.optBoolean("oled")) (SystemClock.elapsedRealtime() / 60_000).toInt() % 9 else 4
        clock.translationX = dp((slot % 3 - 1) * 35).toFloat()
        clock.translationY = dp((slot / 3 - 1) * 35).toFloat()
        clock.text = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date())
    }

    private fun expireUsbSession() {
        usbExpired = true
        reportPanel("ADB dashboard session ended")
        LiveUsbPanel.clear()
        connected = false
        shouldReload = false
        wake()
        connectionHint.setText(R.string.usb_reconnect_body)
        retryButton.visibility = View.GONE
        connection.visibility = View.VISIBLE
        handler.removeCallbacks(probe)
    }

    private val idleTick = object : Runnable {
        override fun run() {
            if (!active) return
            val now = SystemClock.elapsedRealtime()
            val timeout = prefs.optInt("idleMinutes") * 60_000L
            if (dimReason.isNotEmpty()) {
                val delay = 60_000L - System.currentTimeMillis() % 60_000L
                refreshClock()
                handler.postDelayed(this, delay)
                return
            }
            else if (now >= suppressUntil) {
                if (!connected && !usbExpired && retries >= 2 && prefs.optBoolean("dimOffline")) dim("offline")
                else if (timeout > 0 && now - lastTouch >= timeout) dim("idle")
            }
            val due = if (timeout > 0) lastTouch + timeout else now + 8_000L
            handler.postDelayed(this, (maxOf(due, suppressUntil) - now).coerceIn(500L, 8_000L))
        }
    }

    private fun markDisconnected() {
        connected = false
        shouldReload = true
        if (!loaded || dimReason.isEmpty()) connection.visibility = View.VISIBLE
    }

    private fun reloadPanel() {
        if (usbExpired) return
        shouldReload = false
        panel.loadUrl(resumeUrl)
    }

    private val probe = Runnable { checkConnection() }

    // Coming back to the app or getting a network asks the PC at once instead of waiting for the next probe.
    // Only the probe loop restarts: the settings long poll keeps running.
    private fun probeNow() {
        if (!active) return
        probeRound++
        handler.removeCallbacks(probe)
        handler.post(probe)
    }

    private val network = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            handler.post { probeNow() }
        }
    }

    private fun checkConnection() {
        if (!active || isDestroyed || usbExpired) return
        if (usbSession && !loaded) {
            if (shouldReload) expireUsbSession()
            else handler.postDelayed(probe, 3000)
            return
        }
        val generation = probeGeneration
        val round = probeRound
        val probeUrl = address.resolve("/api/ping").toString()
        val sessionCookie = if (usbSession) CookieManager.getInstance().getCookie(resumeUrl) else null
        worker.execute {
            val status = runCatching {
                val conn = URL(probeUrl).openConnection() as HttpURLConnection
                try {
                    conn.requestMethod = "HEAD"
                    conn.instanceFollowRedirects = false
                    conn.connectTimeout = 1800
                    conn.readTimeout = 1800
                    conn.useCaches = false
                    if (sessionCookie != null) conn.setRequestProperty("Cookie", sessionCookie)
                    conn.responseCode
                } finally {
                    conn.disconnect()
                }
            }.getOrDefault(0)
            val reachable = status in 200..299 || (!usbSession && status == 403)
            handler.post {
                if (!active || isDestroyed || generation != probeGeneration || round != probeRound || usbExpired) return@post
                if (usbSession && status in setOf(401, 403)) {
                    expireUsbSession()
                    return@post
                }
                if (reachable) {
                    if (retries >= 2) reportPanel("PC reachable again")
                    retries = 0
                    connected = true
                    if (dimReason == "offline") wake()
                    // Right after a resume the PC may not know this address again until the first sync lands.
                    val accessChanged = !usbSession && synced && waitingAccess == (status in 200..299)
                    if (accessChanged) waitingAccess = status == 403
                    if (shouldReload || (loaded && accessChanged)) reloadPanel()
                } else {
                    retries++
                    if (retries == 2) {
                        reportPanel("PC no longer reachable")
                        markDisconnected()
                    }
                    // The cable or the PC's USB link is gone, and its adb tunnel never comes back by itself.
                    if (usbSession && retries >= 4) {
                        expireUsbSession()
                        return@post
                    }
                }
                handler.postDelayed(probe, if (dimReason.isNotEmpty() && !usbSession) 20_000 else if (reachable) 8_000 else 4_000)
            }
        }
    }

    // OLED protection moves the whole screen (dashboard, PC screens and standby) one dp a minute,
    // back and forth across a 5 by 5 grid of positions up to 2 dp from the centre, so no pixel stays lit the same way.
    private val pixelShift = object : Runnable {
        override fun run() {
            if (!active) return
            shift = (shift + 1) % 48
            val step = if (shift < 25) shift else 48 - shift
            val row = step / 5
            val column = if (row % 2 == 0) step % 5 else 4 - step % 5
            val enabled = prefs.optBoolean("oled")
            val dp = resources.displayMetrics.density
            root.translationX = if (enabled) (column - 2) * dp else 0f
            root.translationY = if (enabled) (row - 2) * dp else 0f
            handler.postDelayed(this, 60_000)
        }
    }

    private val sync = Runnable { syncPreferences() }

    private fun syncPreferences() {
        if (!active || isDestroyed || syncFailed) return
        val ticket = usbTicket
        val current = if (usbSession) usbManagement else storage.session()?.takeIf {
            parseHttp(it.origin)?.let { remote -> sameOrigin(address, remote) } == true
        }
        if (current == null && ticket == null) return
        val revision = if (usbSession) usbAck else storage.ack()
        val actions = if (usbSession) LiveUsbPanel.actions else wifiActions
        val actionAck = actions.pending()
        val state = device.snapshot()
        val settings = storage.displaySettings(prefs)
        val generation = probeGeneration
        if (current == null) usbTicket = null
        syncWorker.execute {
            val paired = runCatching {
                current ?: CompanionClient.pair(PairingLink("${address.scheme}://${address.rawAuthority}/", ticket!!))
            }
            val result = paired.fold(
                onSuccess = { runCatching { CompanionClient.sync(it, state, settings, revision, actionAck, wait = 20) } },
                onFailure = { Result.failure(it) },
            )
            handler.post {
                if (isDestroyed) return@post
                // A pairing that never reached the PC may try the ticket again.
                if (current == null && paired.exceptionOrNull().let { it != null && it !is CompanionHttpError }) usbTicket = ticket
                if (usbSession && current == null && paired.isSuccess) {
                    usbManagement = paired.getOrThrow()
                    LiveUsbPanel.management = usbManagement
                }
                if (!active || generation != probeGeneration) return@post
                val response = result.getOrNull()
                if (response == null) {
                    val status = (result.exceptionOrNull() as? CompanionHttpError)?.status
                    if (status in setOf(401, 403, 404, 410)) {
                        reportSync("device authorization ended")
                        syncFailed = true
                        usbTicket = null
                    } else {
                        reportSync("sync temporarily unavailable")
                        handler.postDelayed(sync, 5_000)
                    }
                    return@post
                }
                reportSync("sync connected")
                synced = true
                val nextRevision = response.optLong("revision", -1L)
                val remote = response.optJSONObject("settings")
                val oldPin = prefs.optBoolean("pinScreen")
                val nextPrefs = storage.adopt(prefs, response, revision)
                if (nextPrefs != null) {
                    prefs = nextPrefs
                    val newPin = prefs.optBoolean("pinScreen")
                    if (newPin && !oldPin) applyScreenPin()
                    if (!newPin && oldPin) unpin()
                    device.applyAudio(remote!!)
                    refreshBatteryGuard()
                    applyImmersive()
                    root.requestApplyInsets()
                    setBrightness(dimReason.isNotEmpty())
                    if (dimReason.isNotEmpty()) refreshClock()
                    if (!prefs.optBoolean("oled")) {
                        root.translationX = 0f
                        root.translationY = 0f
                    }
                    if (usbSession) {
                        usbAck = nextRevision
                        LiveUsbPanel.ack = nextRevision
                    } else storage.acknowledge(nextRevision)
                }
                val command = response.optJSONObject("action")?.let {
                    panelAction(it.optString("id"), it.optString("kind"))
                }
                if (command != null && !actions.alreadyHandled(command) && hasWindowFocus() && loaded) {
                    val receipt = actions.record(command, launchRequestedSettings(command.kind))
                    if (!usbSession) storage.recordAction(receipt)
                    CompanionClient.sendReceipt(paired.getOrThrow(), device.snapshot(), storage.displaySettings(prefs),
                        if (usbSession) usbAck else storage.ack(), receipt)
                }
                // A pending action makes the PC answer at once: slow down until the screen can take it.
                handler.postDelayed(sync, if (response.has("action")) 3_000 else 250)
            }
        }
    }

    private fun launchRequestedSettings(kind: String): Boolean {
        val manager = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        if (manager.lockTaskModeState != ActivityManager.LOCK_TASK_MODE_NONE) return false
        return runCatching {
            when (kind) {
                OPEN_COMPANION_SETTINGS -> openSettings()
                OPEN_ANDROID_SETTINGS -> startActivity(Intent(Settings.ACTION_SETTINGS))
                else -> return false
            }
        }.isSuccess
    }

    private fun reportPanel(phase: String) {
        if (panelPhase == phase) return
        panelPhase = phase
        Log.i(COMPANION_LOG, phase)
    }

    private fun reportSync(phase: String) {
        if (syncPhase == phase) return
        syncPhase = phase
        Log.i(COMPANION_LOG, phase)
    }

    override fun onResume() {
        super.onResume()
        if (!::panel.isInitialized) return
        active = true
        chargeController.running = true
        lastChargeCheck = -60_000L
        synced = false
        probeGeneration++
        prefs = storage.read()
        lastTouch = SystemClock.elapsedRealtime()
        if (dimReason.isNotEmpty()) wake()
        applyImmersive()
        refreshBatteryGuard()
        if (dimReason.isEmpty()) panel.onResume()
        else pausePanelWork()
        runCatching { getSystemService(ConnectivityManager::class.java)?.registerDefaultNetworkCallback(network, handler) }
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_POWER_CONNECTED)
            addAction(Intent.ACTION_POWER_DISCONNECTED)
            addAction(Intent.ACTION_BATTERY_CHANGED)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU)
            registerReceiver(power, filter, Context.RECEIVER_NOT_EXPORTED)
        else registerReceiver(power, filter)
        powerRegistered = true
        if (Build.VERSION.SDK_INT >= 29) {
            thermalObserver = SystemThermalObserver(this) { handler.post { refreshBatteryGuard() } }
            runCatching { thermalObserver?.start() }
        }
        handler.post(idleTick)
        handler.post(batteryTick)
        handler.post(updateTick)
        handler.post(probe)
        handler.post(sync)
        handler.postDelayed(pixelShift, 60_000)
    }

    override fun onPause() {
        active = false
        chargeController.running = false
        chargeWorker.execute { chargeController.stop() }
        probeGeneration++
        handler.removeCallbacks(idleTick)
        handler.removeCallbacks(batteryTick)
        handler.removeCallbacks(updateTick)
        if (Build.VERSION.SDK_INT >= 29) runCatching { thermalObserver?.stop() }
        thermalObserver = null
        resumePanelWork()
        handler.removeCallbacks(probe)
        handler.removeCallbacks(sync)
        handler.removeCallbacks(pixelShift)
        runCatching { getSystemService(ConnectivityManager::class.java)?.unregisterNetworkCallback(network) }
        if (powerRegistered) {
            unregisterReceiver(power)
            powerRegistered = false
        }
        if (::panel.isInitialized) panel.onPause()
        super.onPause()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus || !::panel.isInitialized) return
        applyImmersive()
        probeNow()
    }

    override fun onDestroy() {
        resumePanelWork()
        handler.removeCallbacksAndMessages(null)
        worker.shutdownNow()
        syncWorker.shutdownNow()
        chargeController.running = false
        chargeWorker.execute { chargeController.stop() }
        chargeWorker.shutdown()
        if (::panel.isInitialized) {
            root.removeView(panel)
            panel.destroy()
        }
        super.onDestroy()
    }
}

internal const val COMPANION_LOG = "DashHubCompanion"
