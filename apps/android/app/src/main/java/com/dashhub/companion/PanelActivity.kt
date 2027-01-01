package com.dashhub.companion

import android.app.ActivityManager
import android.app.KeyguardManager
import android.content.Context
import android.content.BroadcastReceiver
import android.content.Intent
import android.content.MutableContextWrapper
import android.content.IntentFilter
import android.graphics.Color
import android.graphics.Rect
import android.net.Uri
import android.graphics.Typeface
import android.net.http.SslError
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Build
import androidx.activity.ComponentActivity
import androidx.activity.addCallback
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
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
import androidx.core.content.ContextCompat
import androidx.core.widget.TextViewCompat
import com.google.android.material.button.MaterialButton
import java.lang.ref.WeakReference
import java.net.URI
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors
import kotlin.concurrent.thread
import com.google.android.material.R as M

class PanelActivity : ComponentActivity() {
    private lateinit var panel: WebView
    private lateinit var root: FrameLayout
    private var cutout = IntArray(4)
    private lateinit var idle: FrameLayout
    private lateinit var clock: TextView
    private lateinit var connection: LinearLayout
    private lateinit var connectionTitle: TextView
    private lateinit var connectionHint: TextView
    private lateinit var retryButton: MaterialButton
    private lateinit var bluetoothButton: MaterialButton
    private val bluetooth = BluetoothAccess(this) { ready ->
        if (ready) {
            showConnection(failed = false)
            probeNow()
        }
    }
    private lateinit var address: URI
    private lateinit var named: URI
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
    private var hosted = false
    private var waitingAccess = false
    private var usbExpired = false
    private var dimReason = ""
    private var lastTouch = 0L
    private var retries = 0
    private var probeGeneration = 0
    @Volatile private var probeRound = 0
    private var probing = false
    private var loadingSince = 0L
    private var powerRegistered = false
    private var usbSession = false
    private var pinPrompted = false
    private var suppressUntil = 0L
    private var swallowWakeGesture = false
    private var pageHeld = false
    private var revealsLeft = 0
    private val sensors by lazy { PhoneSensors(this, ::queueSensors) { if (dimReason == "idle") wake() } }
    private var sensing = false
    private var sensorsQueued = false
    private val sendSensors = Runnable {
        sensorsQueued = false
        postSensors()
    }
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
    private var handedOver = false
    private lateinit var keepKey: String
    private val updates by lazy { CompanionUpdates.get(this) }
    private var updateDialog: androidx.appcompat.app.AlertDialog? = null

    private val updateTick = object : Runnable {
        override fun run() {
            if (!active) return
            updates.check {
                if (active && dimReason.isEmpty()) updateDialog = offerUpdate(updates) {
                    updates.installRequested = true
                    unpin()
                    startActivity(Intent(this@PanelActivity, MainActivity::class.java).setAction(UPDATE_ACTION))
                    finish()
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
        onBackPressedDispatcher.addCallback(this) { leave() }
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
        named = startAddress
        reportPanel("connecting")
        resumeUrl = companionDashboardUrl(address, isHomeApp())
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
        // The screen being replaced may not be destroyed yet: take its page now rather than load another one.
        KeptPanels.current?.get()?.takeIf { it !== this && !it.isDestroyed }?.handOverPanel()?.let(KeptPanels::keep)
        KeptPanels.current = WeakReference(this)
        keepKey = if (usbSession) "usb " + Uri.parse(startUrl).let { "${it.scheme}://${it.encodedAuthority}" } else "lan $startUrl"
        val kept = KeptPanels.take(keepKey)
        panel = kept?.view?.also(::adoptPanel) ?: createPanel()
        root.addView(panel, FrameLayout.LayoutParams(-1, -1))
        connection = connectionNotice()
        root.addView(connection, FrameLayout.LayoutParams(-1, -1))
        showConnection(failed = false)
        root.setOnApplyWindowInsetsListener { _, insets ->
            val full = prefs.optBoolean("fullScreen")
            if (Build.VERSION.SDK_INT >= 30) {
                val safe = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                if (full) root.setPadding(0, 0, 0, 0) else root.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            }
            if (Build.VERSION.SDK_INT >= 28) {
                val hole = insets.displayCutout.takeIf { full }
                cutout = intArrayOf(hole?.safeInsetLeft ?: 0, hole?.safeInsetTop ?: 0, hole?.safeInsetRight ?: 0, hole?.safeInsetBottom ?: 0)
                if (ownsPanel()) PanelZoom.setCutout(panel, cutout)
            }
            insets
        }
        // A swipe from the edge belongs to the dashboard's own navigation, not to Android's back gesture.
        if (Build.VERSION.SDK_INT >= 29) root.addOnLayoutChangeListener { view, left, top, right, bottom, _, _, _, _ ->
            view.systemGestureExclusionRects = if (prefs.optBoolean("fullScreen")) listOf(Rect(0, 0, right - left, bottom - top)) else emptyList()
        }
        clock = TextView(this).apply {
            textSize = 31f
            typeface = Typeface.create("sans-serif-light", Typeface.NORMAL)
            setTextColor(Color.rgb(160, 166, 174))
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
        applyLockScreen()
        setBrightness(false)
        if (kept != null) {
            // The page is still live: show it at once and let the first probe confirm the PC in the background.
            address = kept.address
            resumeUrl = companionDashboardUrl(address, isHomeApp())
            loaded = true
            connected = true
            shouldReload = resumeUrl != kept.resumeUrl
            hideConnection(fade = false)
            reportPanel("dashboard kept")
        }
        // Over Wi-Fi the first probe opens the page, once the PC knows this address.
        else if (usbSession) panel.loadUrl(startUrl) else shouldReload = true
    }

    private fun createPanel(): WebView = preparePanel(WebView(MutableContextWrapper(this)))

    private fun adoptPanel(view: WebView) {
        (view.context as? MutableContextWrapper)?.baseContext = this
        preparePanel(view)
    }

    // Gives the loaded page to the next dashboard screen. This screen no longer touches it afterwards.
    private fun handOverPanel(): KeptPanel? {
        if (!ownsPanel() || !loaded || !connected || waitingAccess || usbExpired) return null
        stopWork()
        resumePanelWork()
        root.removeView(panel)
        handedOver = true
        return KeptPanel(keepKey, panel, address, resumeUrl)
    }

    private fun applyGraphics(view: WebView) =
        view.evaluateJavascript(graphicsScript(prefs.optString("graphics").takeIf { it != "auto" } ?: autoGraphics()), null)

    private fun ownsPanel() = ::panel.isInitialized && !handedOver

    @Suppress("SetJavaScriptEnabled")
    private fun preparePanel(view: WebView): WebView = view.apply {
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
        PanelZoom.set(this, prefs.optInt("zoom"))
        PanelZoom.setCutout(this, cutout)
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(this, false)
        webChromeClient = WebChromeClient()
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
                val next = parseHttp(request.url.toString()) ?: return true
                if (!sameOrigin(address, next)) return true
                if (request.method == "GET" && openCompanionPage(next)) return true
                return next.rawPath != "/"
            }

            // Android 6 only calls this overload, for subframes too, so only companion pages and non-web schemes are caught here.
            @Deprecated("Deprecated in Java")
            override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean {
                val next = parseHttp(url) ?: return true
                return sameOrigin(address, next) && openCompanionPage(next)
            }

            override fun onPageCommitVisible(view: WebView, url: String) {
                PanelZoom.apply(view)
                applyGraphics(view)
            }

            override fun onPageFinished(view: WebView, url: String) {
                PanelZoom.apply(view)
                applyGraphics(view)
                // Loading again over a stuck load reports the one it cancels as finished.
                if (view.progress <= 10) return
                val current = parseHttp(url) ?: return
                if (!sameOrigin(address, current) || shouldReload || usbExpired || current.rawQuery.orEmpty().startsWith("usb=")) return
                loaded = true
                connected = true
                coverPage()
                loadingSince = 0L
                reportPanel(if (waitingAccess) "waiting for screen access" else "dashboard loaded")
                revealPage()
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

            // Android 5 only calls this older overload, and only for the main frame.
            @Deprecated("Deprecated in Java")
            override fun onReceivedError(view: WebView, errorCode: Int, description: String?, failingUrl: String?) {
                if (Build.VERSION.SDK_INT >= 23) return
                reportPanel("WebView connection failed")
                markDisconnected()
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, error: WebResourceResponse) {
                if (!request.isForMainFrame) return
                if (!usbSession && error.statusCode == 403) {
                    waitingAccess = true
                    if (hosted) markDisconnected()
                    reportPanel("waiting for screen access")
                    removedByPc()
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
                probeSoon()
                return true
            }
        }
    }

    // The page is loaded before the Hub has drawn anything: the connection screen covers that black gap.
    private fun revealPage() {
        revealsLeft = REVEAL_TRIES
        handler.removeCallbacks(reveal)
        handler.post(reveal)
    }

    private val reveal = object : Runnable {
        override fun run() {
            if (!ownsPanel() || !connected || shouldReload || removedByPc()) return
            panel.evaluateJavascript(PAGE_DRAWN) { drawn ->
                if (!ownsPanel() || !connected || shouldReload) return@evaluateJavascript
                if (drawn == "true" || --revealsLeft <= 0) hideConnection(fade = true)
                else handler.postDelayed(this, 100)
            }
        }
    }

    private fun connectionNotice() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER
        setPadding(dp(24), dp(24), dp(24), dp(24))
        setBackgroundColor(Color.rgb(13, 15, 18))
        // Taps stay here instead of reaching the dashboard hidden below.
        isClickable = true
        connectionTitle = TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_HeadlineSmall)
            setTextColor(Color.rgb(241, 231, 228))
            gravity = Gravity.CENTER
        }
        addView(connectionTitle)
        connectionHint = TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_BodyLarge)
            text = getString(if (usbSession) R.string.waiting_usb else R.string.waiting_lan)
            setTextColor(Color.rgb(179, 184, 191))
            gravity = Gravity.CENTER
            maxWidth = dp(420)
            setPadding(0, dp(8), 0, 0)
        }
        addView(connectionHint)
        retryButton = MaterialButton(context).apply {
            text = getString(R.string.try_again)
            setOnClickListener {
                wake()
                shouldReload = true
                retries = 0
                showConnection(failed = false)
                probeNow()
            }
        }
        addView(retryButton, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(20) })
        bluetoothButton = MaterialButton(context, null, M.attr.materialButtonTonalStyle).apply {
            setText(R.string.bluetooth_use)
            setIconResource(R.drawable.ic_bluetooth)
            iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START
            setOnClickListener { bluetooth.ask() }
        }
        addView(bluetoothButton, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(4) })
        addView(MaterialButton(context, null, M.attr.materialButtonTonalStyle).apply {
            setText(R.string.open_apps)
            setIconResource(R.drawable.ic_apps)
            iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START
            setOnClickListener { openApps() }
        }, LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(4) })
        addView(MaterialButton(context, null, androidx.appcompat.R.attr.borderlessButtonStyle).apply {
            setText(R.string.device_settings)
            setOnClickListener { openSettings() }
        }, LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(4) })
    }

    private val slowConnection: Runnable = object : Runnable {
        override fun run() {
            // The PC answered and its page is on its way: a slow device is not a failure.
            if (connected && (loadingSince == 0L || SystemClock.elapsedRealtime() - loadingSince < 15_000)) handler.postDelayed(this, 5_000)
            else showConnection(failed = true)
        }
    }

    // The help and the buttons only appear once the PC did not answer, not on every opening.
    private fun showConnection(failed: Boolean) {
        handler.removeCallbacks(slowConnection)
        connectionTitle.text = if (failed || usbSession) getString(R.string.waiting_for_pc)
            else getString(R.string.status_checking, named.rawAuthority)
        for (index in 1 until connection.childCount) connection.getChildAt(index).visibility = if (failed) View.VISIBLE else View.GONE
        connection.animate().cancel()
        connection.alpha = 1f
        connection.visibility = View.VISIBLE
        bluetoothButton.visibility = if (failed && !usbSession && storage.bluetoothPc() != null &&
            BluetoothTunnel.missing(this) in setOf("permission", "off")) View.VISIBLE else View.GONE
        if (!usbSession) connectionHint.setText(if (BluetoothTunnel.stuck) R.string.bluetooth_stuck else R.string.waiting_lan)
        if (!failed) handler.postDelayed(slowConnection, 5_000)
    }

    // The PC's refusal page has no way to the settings, where a new code is scanned.
    private fun removedByPc(): Boolean {
        if (usbSession || !syncFailed || !waitingAccess) return false
        if (hosted) markDisconnected()
        showConnection(failed = true)
        connectionTitle.setText(R.string.status_revoked)
        connectionHint.visibility = View.GONE
        return true
    }

    private fun hideConnection(fade: Boolean) {
        handler.removeCallbacks(slowConnection)
        if (fade) connection.animate().alpha(0f).setDuration(250).withEndAction { connection.visibility = View.GONE }
        else connection.visibility = View.GONE
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()

    @Suppress("DEPRECATION")
    private fun applyImmersive() {
        val full = prefs.optBoolean("fullScreen")
        if (Build.VERSION.SDK_INT >= 28) window.attributes = window.attributes.apply {
            layoutInDisplayCutoutMode = when {
                !full -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT
                Build.VERSION.SDK_INT >= 30 -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                else -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
        }
        root.requestApplyInsets()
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
        if (manager.lockTask() == ActivityManager.LOCK_TASK_MODE_NONE) {
            pinPrompted = true
            runCatching { startLockTask() }
        }
    }

    private fun openCompanionPage(next: URI): Boolean {
        if (next.rawQuery != null) return false
        when (next.rawPath) {
            "/_companion/settings" -> openSettings()
            "/_companion/apps" -> openApps()
            "/_companion/quit" -> quit()
            else -> return false
        }
        return true
    }

    private fun unpin() {
        val manager = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        if (manager.lockTask() == ActivityManager.LOCK_TASK_MODE_PINNED) runCatching { stopLockTask() }
        pinPrompted = false
    }

    // The drawer needs no session: from here it stays reachable while the PC is off.
    private fun openApps() {
        unpin()
        startActivity(Intent(this, AppDrawerActivity::class.java))
    }

    private fun quit() {
        if (isHomeApp()) return openApps()
        unpin()
        finishAndRemoveTask()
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
        val flag = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        if ((window.attributes.flags and flag != 0) == hold) return
        if (hold) window.addFlags(flag)
        else window.clearFlags(flag)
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
        if (!ownsPanel() || timersPaused || !loaded) return
        panel.onPause()
        panel.pauseTimers()
        timersPaused = true
    }

    private fun resumePanelWork() {
        if (!ownsPanel() || !timersPaused) return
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
            if (dimReason.isNotEmpty() && !pageStays()) pausePanelWork()
            handler.postDelayed(this, 15_000)
        }
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_DOWN) {
            lastTouch = SystemClock.elapsedRealtime()
            if (dimReason.isNotEmpty()) {
                swallowWakeGesture = idle.visibility == View.VISIBLE
                wake()
                // The next tick may be a minute away, too late to dim the pet again.
                if (hosted) {
                    handler.removeCallbacks(idleTick)
                    handler.postDelayed(idleTick, 8_000)
                }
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
        if (!connected && !hosted && retries >= 2) showConnection(failed = true)
        setBrightness(false)
        applyAwake()
        if (!connected) probeNow()
    }

    private fun dim(reason: String) {
        updateDialog?.takeIf { it.isShowing }?.let {
            it.dismiss()
            updates.offered = 0
        }
        dimReason = if (thermalStage >= 3) "thermal" else reason
        heatNotice.visibility = if (dimReason == "thermal") View.VISIBLE else View.GONE
        coverPage()
        setBrightness(true)
        applyAwake()
    }

    private fun pageStays() = keepsPage(dimReason, hosted, prefs.optString("idleStyle"), loaded && connected)

    private fun coverPage() {
        if (dimReason.isEmpty()) return
        if (pageStays()) {
            idle.visibility = View.GONE
            resumePanelWork()
        } else {
            refreshClock()
            idle.visibility = View.VISIBLE
            pausePanelWork()
        }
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
        hosted = false
        reportPanel("ADB dashboard session ended")
        LiveUsbPanel.clear()
        connected = false
        shouldReload = false
        wake()
        connectionHint.setText(R.string.usb_reconnect_body)
        showConnection(failed = true)
        retryButton.visibility = View.GONE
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
                val offline = hosted || (!connected && !usbExpired && retries >= 2)
                dimFor(hosted, offline && prefs.optBoolean("dimOffline"), now - lastTouch, timeout)?.let(::dim)
            }
            val due = if (timeout > 0) lastTouch + timeout else now + 8_000L
            handler.postDelayed(this, (maxOf(due, suppressUntil) - now).coerceIn(500L, 8_000L))
        }
    }

    private fun markDisconnected() {
        connected = false
        shouldReload = true
        hosted = false
        coverPage()
        if (!loaded || dimReason.isEmpty()) showConnection(failed = true)
    }

    private fun pcLost() {
        if (!loaded || !connected || waitingAccess) return markDisconnected()
        panel.evaluateJavascript(PAGE_LOST) { answer ->
            // The PC may have come back, or the screen gone, while the page was answering.
            if (!active || isDestroyed || !ownsPanel() || !connected || retries < 2) return@evaluateJavascript
            if (answer != "true") return@evaluateJavascript markDisconnected()
            hosted = true
            connected = false
            shouldReload = true
            hideConnection(fade = false)
            coverPage()
        }
    }

    private fun pcBack() {
        panel.evaluateJavascript(PAGE_BACK) { answer ->
            if (!hosted || !active || isDestroyed || !ownsPanel() || retries > 0) return@evaluateJavascript
            hosted = false
            connected = true
            if (dimReason == "offline") wake() else coverPage()
            if (answer == "true") shouldReload = false else reloadPanel()
        }
    }

    private fun reloadPanel() {
        if (usbExpired) return
        shouldReload = false
        loadingSince = SystemClock.elapsedRealtime()
        panel.loadUrl(resumeUrl)
    }

    private val probe = Runnable { checkConnection() }

    // Coming back to the app or getting a network asks the PC at once instead of waiting for the next probe.
    // Only the probe loop restarts: the settings long poll keeps running.
    private fun probeNow() {
        if (!active) return
        probeRound++
        probing = true
        handler.removeCallbacks(probe)
        handler.post(probe)
    }

    // An answer already on its way is as good as a new one, and starting over would only delay it.
    private fun probeUnlessAsked() {
        if (!probing) probeNow()
    }

    private fun probeSoon() {
        if (!active) return
        handler.removeCallbacks(probe)
        handler.postDelayed(probe, 1_000)
    }

    private val network = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            handler.post { probeNow() }
        }

        override fun onLost(network: Network) {
            handler.post { probeNow() }
        }

        // The same network can hand this phone a new address.
        override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) {
            handler.post { probeNow() }
        }
    }

    private fun checkConnection() {
        if (!active || isDestroyed || usbExpired) return
        // The first USB page signs in with a one-time link: nothing to ask before it is loaded or has failed.
        if (usbSession && !loaded && !shouldReload) {
            handler.postDelayed(probe, 3000)
            return
        }
        val generation = probeGeneration
        val round = probeRound
        val saved = named
        val sessionCookie = if (usbSession) CookieManager.getInstance().getCookie(resumeUrl) else null
        val session = wifiSession()
        val misses = retries
        val opening = !connected
        probing = true
        worker.execute {
            // Coming back asks several times at once (screen, focus, network): only the last one is worth waiting for.
            if (round != probeRound) return@execute
            val tunnel = if (usbSession) null else BluetoothTunnel.origin(session)
            var target = if (tunnel == null || BluetoothTunnel.directDue()) resolvePc(saved) else null
            fun ping() = target?.let { CompanionClient.ping(it, sessionCookie) } ?: 0
            var status = ping()
            // The PC lets a paired screen in by the address of its last check-in:
            // at a new address, or after a long pause, check in and ask again.
            if (status == 403 && session != null && runCatching {
                    CompanionClient.sync(session.copy(origin = target.toString()), device.snapshot(), org.json.JSONObject(), storage.ack())
                }.isSuccess) status = ping()
            // The network leads to the PC, again or still: faster than Bluetooth, so the page stays on it.
            if (!usbSession && pcAnswers(status)) BluetoothTunnel.close()
            else if (tunnel != null) {
                target = URI(tunnel)
                status = CompanionClient.ping(URI(tunnel), BluetoothTunnel.cookie, 8_000)
            }
            val reachable = status in 200..299 || (!usbSession && status == 403)
            if (!reachable && tunnel == null && session != null && (opening || misses >= 1)) {
                // The tunnel keeps this callback long after the screen is closed.
                val screen = WeakReference(this)
                BluetoothTunnel.connect(this, session) { screen.get()?.let { it.handler.post { if (!it.isDestroyed) it.probeNow() } } }
            }
            // The app may have found the PC first, and only one search a minute runs for both.
            val moved = if (reachable || usbSession) null else movedAddress(saved)
            // The search takes seconds: on its own thread, it cannot hide a PC that comes back at the same address.
            if (!reachable && moved == null && misses >= 1 && session != null) thread(name = "pc-find") {
                PcFinder.find(this, session)?.takeIf { storage.move(session, it) }?.let { found ->
                    handler.post { if (!isDestroyed && !sameOrigin(named, URI(found))) followPc(found) }
                }
            }
            handler.post {
                if (isDestroyed) return@post
                if (round == probeRound) probing = false
                if (moved != null) {
                    followPc(moved)
                    return@post
                }
                if (!active || generation != probeGeneration || round != probeRound || usbExpired) return@post
                // The PC's name points to another address now: follow it.
                if (target != null && !sameOrigin(target, address)) {
                    address = target
                    resumeUrl = companionDashboardUrl(address, isHomeApp())
                    shouldReload = true
                    if (hosted) markDisconnected()
                }
                releasePage.run()
                if (usbSession && status in setOf(401, 403)) {
                    expireUsbSession()
                    return@post
                }
                if (reachable) {
                    if (retries >= 2) reportPanel("PC reachable again")
                    retries = 0
                    if (hosted && status !in 200..299) markDisconnected()
                    if (hosted) pcBack()
                    else {
                        connected = true
                        if (dimReason == "offline") wake() else coverPage()
                        val accessChanged = !usbSession && waitingAccess == (status in 200..299)
                        if (accessChanged) waitingAccess = status == 403
                        // A WebView can wait forever on a connection from before the outage, with nothing received (10 %) and no error.
                        val stuck = loadingSince > 0 && panel.progress <= 10 && SystemClock.elapsedRealtime() - loadingSince >= 4_000
                        if (shouldReload || stuck || (loaded && accessChanged)) reloadPanel()
                    }
                } else {
                    retries++
                    // Asked again while the page still counts as connected: its answer may have come too late the first time.
                    if (!hosted && (retries == 2 || (retries > 2 && connected))) {
                        reportPanel("PC no longer reachable")
                        pcLost()
                    } else if (!connected && !hosted && dimReason.isEmpty()) showConnection(failed = true)
                    // The cable or the PC's USB link is gone, and its adb tunnel never comes back by itself.
                    if (usbSession && retries >= 4) {
                        expireUsbSession()
                        return@post
                    }
                }
                handler.removeCallbacks(probe)
                handler.postDelayed(probe, if (dimReason.isNotEmpty() && !usbSession) 20_000 else if (reachable) 5_000 else 2_500)
            }
        }
    }

    private val releasePage = Runnable {
        if (pageHeld) {
            pageHeld = false
            if (active && dimReason.isEmpty()) panel.onResume()
        }
    }

    private fun movedAddress(current: URI) = storage.read().optString("address").takeIf { saved ->
        parseHttp(saved)?.let { !sameOrigin(it, current) } == true
    }

    private fun followPc(origin: String) {
        reportPanel("PC found at another address")
        named = URI(origin)
        address = named
        resumeUrl = companionDashboardUrl(address, isHomeApp())
        shouldReload = true
        if (hosted) markDisconnected()
        // A screen built again from this intent must not go back to the old address.
        intent.putExtra(PANEL_URL, origin)
        prefs = storage.read()
        if (!active) return
        // Answers still on their way from the old address are dropped, and both loops start again on the new one.
        probeGeneration++
        handler.removeCallbacks(sync)
        handler.post(sync)
        probeNow()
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

    private fun wifiSession() = if (usbSession || syncFailed) null else storage.session()?.takeIf {
        parseHttp(it.origin)?.let { remote -> sameOrigin(named, remote) } == true
    }?.let { session ->
        // Once the link is closed, its port may belong to another app: the token never goes there.
        val to = if (isLoopback(address) && !BluetoothTunnel.leads(address.toString())) named else address
        session.copy(origin = "${to.scheme}://${to.rawAuthority}/")
    }

    private fun syncPreferences() {
        if (!active || isDestroyed || syncFailed) return
        val ticket = usbTicket
        val current = if (usbSession) usbManagement else wifiSession()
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
                    // Over Wi-Fi a 403 is the PC refusing this address (a VPN, another network), not the pairing.
                    if (status in setOf(401, 404, 410) || (status == 403 && usbSession)) {
                        reportSync("device authorization ended")
                        syncFailed = true
                        usbTicket = null
                        removedByPc()
                    } else {
                        reportSync("sync temporarily unavailable")
                        // A DashHub that closes drops this call at once, well before the next probe.
                        if (connected) probeUnlessAsked()
                        handler.postDelayed(sync, 5_000)
                    }
                    return@post
                }
                // The PC drops the readings of a phone it lost, so send them again once it answers.
                if (sensing && syncPhase != "sync connected") postSensors()
                reportSync("sync connected")
                val nextRevision = response.optLong("revision", -1L)
                if (!usbSession) storage.learnBluetooth(response)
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
                    coverPage()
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
        if (manager.lockTask() != ActivityManager.LOCK_TASK_MODE_NONE) return false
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

    private fun queueSensors(urgent: Boolean) {
        if (urgent) {
            handler.removeCallbacks(sendSensors)
            sensorsQueued = false
            postSensors()
        } else if (!sensorsQueued) {
            sensorsQueued = true
            handler.postDelayed(sendSensors, 1_000)
        }
    }

    private fun postSensors() {
        val session = (if (usbSession) usbManagement else wifiSession()) ?: return
        CompanionClient.sendSensors(session, sensors.readings.json())
    }

    private fun reportSync(phase: String) {
        if (syncPhase == phase) return
        syncPhase = phase
        Log.i(COMPANION_LOG, phase)
    }

    override fun onResume() {
        super.onResume()
        if (!ownsPanel() || active) return
        // The app or the watch service may have found the PC at another address while this screen was away.
        if (!usbSession) movedAddress(named)?.let(::followPc)
        active = true
        stopService(Intent(this, PcWatchService::class.java))
        applyLockScreen()
        chargeController.running = true
        lastChargeCheck = -60_000L
        probeGeneration++
        prefs = storage.read()
        PanelZoom.set(panel, prefs.optInt("zoom"))
        applyGraphics(panel)
        applyScreenPin()
        lastTouch = SystemClock.elapsedRealtime()
        // Wi-Fi often needs a few seconds once the screen is back on: don't go dark for being offline at once.
        suppressUntil = lastTouch + 15_000
        if (dimReason.isNotEmpty()) wake()
        applyImmersive()
        refreshBatteryGuard()
        // A loaded Wi-Fi page stays paused until the first probe: the PC may have to learn this address again first.
        // Not for long: a paused page can be black, and a PC that is off never answers.
        pageHeld = !usbSession && loaded && dimReason.isEmpty()
        if (pageHeld) handler.postDelayed(releasePage, 700)
        if (!connected && !usbExpired) {
            retries = 0
            if (!hosted) showConnection(failed = false)
        }
        if (dimReason.isNotEmpty()) pausePanelWork()
        else if (!pageHeld) panel.onResume()
        runCatching {
            val connectivity = ContextCompat.getSystemService(this, ConnectivityManager::class.java)
            if (Build.VERSION.SDK_INT >= 26) connectivity?.registerDefaultNetworkCallback(network, handler)
            else connectivity?.registerNetworkCallback(NetworkRequest.Builder().addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).build(), network)
        }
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
        probeNow()
        handler.post(sync)
        handler.postDelayed(pixelShift, 60_000)
        sensing = prefs.optBoolean("sensors")
        if (sensing) sensors.start()
        InputService.resume(this)
        HardwareLink.hold(this, this)
    }

    // In split screen on Android 9 and older, the window without focus is paused but still on screen: it stays live.
    override fun onPause() {
        if (Build.VERSION.SDK_INT < 24 || !isInMultiWindowMode) stopWork()
        super.onPause()
    }

    override fun onStop() {
        stopWork()
        super.onStop()
    }

    private fun stopWork() {
        if (!active) return
        active = false
        HardwareLink.release(this, this)
        chargeController.running = false
        chargeWorker.execute { chargeController.stop() }
        probeGeneration++
        handler.removeCallbacks(idleTick)
        handler.removeCallbacks(batteryTick)
        handler.removeCallbacks(updateTick)
        if (sensing) {
            sensing = false
            sensors.stop()
            handler.removeCallbacks(sendSensors)
            sensorsQueued = false
            postSensors()
        }
        if (Build.VERSION.SDK_INT >= 29) runCatching { thermalObserver?.stop() }
        thermalObserver = null
        resumePanelWork()
        handler.removeCallbacks(probe)
        handler.removeCallbacks(releasePage)
        handler.removeCallbacks(sync)
        handler.removeCallbacks(pixelShift)
        runCatching { ContextCompat.getSystemService(this, ConnectivityManager::class.java)?.unregisterNetworkCallback(network) }
        if (powerRegistered) {
            unregisterReceiver(power)
            powerRegistered = false
        }
        if (ownsPanel()) panel.onPause()
        // A dedicated screen that goes dark on power is turned back on when the PC returns.
        if (!usbSession && storage.usageMode() == UsageMode.DEDICATED && health.read().plugged == true &&
            ContextCompat.getSystemService(this, PowerManager::class.java)?.isInteractive == false)
            runCatching { ContextCompat.startForegroundService(this, Intent(this, PcWatchService::class.java).putExtra(PANEL_URL, named.toString())) }
    }

    // A dedicated screen with no PIN or pattern skips Android's swipe screen. A secure lock is never bypassed.
    @Suppress("DEPRECATION")
    private fun applyLockScreen() {
        val open = storage.usageMode() == UsageMode.DEDICATED &&
            ContextCompat.getSystemService(this, KeyguardManager::class.java)?.isKeyguardSecure == false
        val flags = WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD
        if (open) window.addFlags(flags) else window.clearFlags(flags)
    }

    // Back leaves the app with the dashboard still in front, so coming back shows it again. As the Home app there is nothing behind it to show.
    // A screen the PC refuses has nothing to show either: Back goes to the settings.
    private fun leave() {
        if (waitingAccess) openSettings()
        else if (!isHomeApp()) moveTaskToBack(true)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus || !ownsPanel()) return
        applyImmersive()
        probeUnlessAsked()
    }

    override fun onDestroy() {
        resumePanelWork()
        handler.removeCallbacksAndMessages(null)
        worker.shutdownNow()
        syncWorker.shutdownNow()
        chargeController.running = false
        chargeWorker.execute { chargeController.stop() }
        chargeWorker.shutdown()
        if (ownsPanel()) {
            val kept = handOverPanel()
            if (kept != null) KeptPanels.keep(kept)
            else {
                root.removeView(panel)
                panel.destroy()
            }
        }
        super.onDestroy()
    }
}

internal const val COMPANION_LOG = "DashHubCompanion"
private const val REVEAL_TRIES = 80
private const val PAGE_LOST = "!!(window.dashhubLost&&window.dashhubLost())"
private const val PAGE_BACK = "!!(window.dashhubBack&&window.dashhubBack())"
// #app holds a notice, then nothing, then the Hub's opening logo, then the dashboard. A page of the PC without #app is shown as it is.
private const val PAGE_DRAWN = "(function(){var a=document.getElementById('app');return !a||!!a.firstElementChild&&!/too-old|boot/.test(a.firstElementChild.className)})()"

internal class KeptPanel(val key: String, val view: WebView, val address: URI, val resumeUrl: String)

internal object KeptPanels {
    private const val KEEP_MS = 30 * 60_000L
    private val handler = Handler(Looper.getMainLooper())
    private val keeper = PanelKeeper<KeptPanel>(KEEP_MS) { kept ->
        kept.view.resumeTimers()
        kept.view.destroy()
        Log.i(COMPANION_LOG, "kept dashboard released")
    }
    private val expiry = Runnable { keeper.expire(SystemClock.elapsedRealtime()) }
    var current: WeakReference<PanelActivity>? = null

    fun keep(kept: KeptPanel) {
        val view = kept.view
        (view.context as? MutableContextWrapper)?.baseContext = view.context.applicationContext
        // Until a screen takes it back, the page may not navigate, and a crashed renderer just drops it.
        view.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true
            @Deprecated("Deprecated in Java")
            override fun shouldOverrideUrlLoading(view: WebView, url: String) = true
            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                handler.post { keeper.clear() }
                return true
            }
        }
        view.webChromeClient = WebChromeClient()
        view.onPause()
        view.pauseTimers()
        keeper.keep(kept.key, kept, SystemClock.elapsedRealtime())
        handler.removeCallbacks(expiry)
        handler.postDelayed(expiry, KEEP_MS)
    }

    fun release() {
        handler.removeCallbacks(expiry)
        keeper.clear()
    }

    fun take(key: String): KeptPanel? {
        handler.removeCallbacks(expiry)
        return keeper.take(key, SystemClock.elapsedRealtime())?.also { it.view.resumeTimers() }
    }
}
