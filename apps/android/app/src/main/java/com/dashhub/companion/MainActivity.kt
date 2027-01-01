package com.dashhub.companion

import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import android.Manifest
import android.annotation.SuppressLint
import android.app.ActivityManager
import android.app.AppOpsManager
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.drawable.StateListDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.provider.Settings
import android.text.InputType
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.accessibility.AccessibilityNodeInfo
import android.view.animation.DecelerateInterpolator
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.AttrRes
import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import androidx.annotation.StyleRes
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.widget.TextViewCompat
import androidx.core.widget.doAfterTextChanged
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.color.MaterialColors
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.progressindicator.LinearProgressIndicator
import com.google.android.material.slider.Slider
import com.google.android.material.snackbar.Snackbar
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import org.json.JSONObject
import java.util.concurrent.Executors
import kotlin.math.roundToInt
import com.google.android.material.R as M
import androidx.appcompat.R as A

class MainActivity : AppCompatActivity() {
    private val store by lazy { PanelPreferences(this) }
    private val device by lazy { DeviceState(this) }
    private val receipts by lazy { ActionReceipts().apply { store.lastAction()?.let(::restore) } }
    private val worker = Executors.newSingleThreadExecutor()
    private val poller = Executors.newSingleThreadExecutor()
    private val handler = Handler(Looper.getMainLooper())
    private var usbPrompt: AlertDialog? = null
    private var showSettings = false
    // As the Home task root, finishing would reveal another launcher, so Back returns to the dashboard instead.
    private val homeBack = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() {
            if (restorePanel()) return
            isEnabled = false
            onBackPressedDispatcher.onBackPressed()
        }
    }
    private val pageBack = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() = openPage(null)
    }
    private var page: Page? = null
    private var shownPage: Page? = null
    private var homeScroll = 0
    private var focusSettings = false
    private var pairing = false
    private var pairingError = 0
    private var link = Link.CHECKING
    private var live = 0
    private var pendingSave: Runnable? = null
    private var dragging = false
    private var stale = false
    private val scrolls = mutableListOf<ScrollView>()
    private var settingsAnchor: View? = null
    private val statusViews = mutableListOf<Pair<View, TextView>>()
    private var rescan: View? = null
    private var suggestionDraft = ""
    private var suggestionSending = false
    private val feedbackWorker = Executors.newSingleThreadExecutor()
    private var feedbackUnread = 0
    private var feedbackChecked = 0L
    private val updates by lazy { CompanionUpdates.get(this) }
    private val updateViews = mutableListOf<Pair<TextView, MaterialButton>>()
    private var updateCard: View? = null
    private var installFailed = false
    private var resumed = false
    private var leaving = false

    private enum class Link { CHECKING, LIVE, OFFLINE, REVOKED, UNLINKED }
    private enum class Page(@StringRes val title: Int, @StringRes val summary: Int, @DrawableRes val icon: Int) {
        SCREEN(R.string.display, R.string.screen_summary, R.drawable.ic_brightness),
        STANDBY(R.string.standby_title, R.string.standby_summary, R.drawable.ic_standby),
        BATTERY(R.string.battery_title, R.string.battery_summary, R.drawable.ic_battery),
        DEVICE(R.string.usage_device_title, R.string.device_summary, R.drawable.ic_device),
        CONNECTION(R.string.connection, R.string.connection_summary, R.drawable.ic_wifi),
        ABOUT(R.string.about, R.string.about_summary, R.drawable.ic_info),
    }
    private enum class Step { DONE, NOW, LATER }

    private val scan = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == RESULT_OK) result.data?.getStringExtra("qr")?.let(::pairingLink)?.let(::confirmPairing)
    }
    private var pairAfter: PairingLink? = null
    private val bluetooth = BluetoothAccess(this) { ready ->
        val target = pairAfter
        pairAfter = null
        if (ready && target != null) pair(target)
        else if (!ready && target != null) {
            pairingError = R.string.pair_bluetooth_error
            render()
        }
    }
    private var toGrant = listOf<Permission>()
    private var openAfterGrants = false
    private val camera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { render() }

    private val homeRole = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (!isHomeApp()) disableDedicated(false) else store.dismissHome()
        render()
    }
    private val allowUpdates = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (canInstallPackages()) {
            updates.result?.getOrNull()?.let(::installUpdate)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen().setOnExitAnimationListener { splash ->
            splash.iconView.animate().scaleX(1.12f).scaleY(1.12f).setDuration(260).start()
            splash.view.animate().alpha(0f).setDuration(260).setInterpolator(DecelerateInterpolator())
                .withEndAction { splash.remove() }.start()
        }
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        onBackPressedDispatcher.addCallback(this, homeBack)
        onBackPressedDispatcher.addCallback(this, pageBack)
        showSettings = savedInstanceState?.getBoolean("settings") ?: (intent.action == SETTINGS_ACTION)
        page = savedInstanceState?.getString("page")?.let { name -> Page.entries.firstOrNull { it.name == name } }
        focusSettings = savedInstanceState == null && intent.action == SETTINGS_ACTION
        render()
        if (savedInstanceState != null || routeUsb(intent) || intent.action == SETTINGS_ACTION) return
        if (intent.action == UPDATE_ACTION && updates.takeInstallRequest()) return updateAction()
        if (!askPermissions(thenOpen = true)) openOnLaunch()
    }

    private fun openOnLaunch() {
        if (configured() && (intent.hasCategory(Intent.CATEGORY_HOME) || autoOpen())) restorePanel()
    }

    private fun autoOpen() = store.read().optBoolean("autoOpen") && store.usageMode() != null

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("settings", showSettings)
        outState.putString("page", page?.name)
        super.onSaveInstanceState(outState)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (routeUsb(intent)) return
        if (intent.action == SETTINGS_ACTION) showSettingsList()
        else if (intent.action == UPDATE_ACTION) {
            if (!updates.takeInstallRequest()) return
            openPage(null)
            updateAction()
        } else if ((intent.hasCategory(Intent.CATEGORY_HOME) || (intent.hasCategory(Intent.CATEGORY_LAUNCHER) && autoOpen()))
            && configured() && !restorePanel()) render()
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        homeBack.isEnabled = isTaskRoot && isHomeApp()
        render()
        grantNext()
        startLive()
        InputService.resume(this)
        HardwareLink.hold(this, this)
        updates.check {
            if (!resumed) return@check
            paintUpdate()
            if (!leaving) offerUpdate(updates) { updateAction() }
        }
        paintUpdate()
    }

    override fun onPause() {
        resumed = false
        leaving = false
        live++
        HardwareLink.release(this, this)
        pendingSave?.run()
        handler.removeCallbacksAndMessages(null)
        super.onPause()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        render()
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level >= TRIM_MEMORY_MODERATE) KeptPanels.release()
    }

    override fun onDestroy() {
        usbPrompt?.dismiss()
        worker.shutdownNow()
        poller.shutdownNow()
        feedbackWorker.shutdown()
        super.onDestroy()
    }

    // State

    private fun configured() = LiveUsbPanel.url != null || store.read().optString("address").isNotEmpty()

    private fun ready() = configured() && store.usageMode() != null

    private fun remote(): Triple<CompanionSession, Long, Boolean>? =
        LiveUsbPanel.management?.let { Triple(it, LiveUsbPanel.ack, true) }
            ?: store.session()?.let { Triple(BluetoothTunnel.through(it), store.ack(), false) }

    private fun host(): String {
        val address = store.read().optString("address")
        return Uri.parse(address).authority ?: address
    }

    // Live sync with the PC while this screen is open

    private fun startLive() {
        val generation = ++live
        poll(generation)
    }

    private fun poll(generation: Int) {
        val (session, ack, usb) = remote() ?: return
        val state = device.snapshot()
        val settings = store.displaySettings(store.read())
        val pending = (if (usb) LiveUsbPanel.actions else receipts).pending()
        poller.execute {
            val result = runCatching { CompanionClient.sync(session, state, settings, ack, pending, wait = 20) }
            val lost = !usb && result.exceptionOrNull().let { it != null && it !is CompanionHttpError }
            // The next round of this loop reads the saved address again.
            if (lost) {
                runOnUiThread { if (generation == live) showLink(Link.OFFLINE) }
                BluetoothTunnel.connect(this, session)
                if (!BluetoothTunnel.leads(session.origin)) PcFinder.find(this, session)?.let { store.move(session, it) }
            }
            // The PC allows an address and pairs an app separately: its pages can still open once the pairing is gone.
            val ended = !usb && (result.exceptionOrNull() as? CompanionHttpError)?.status in setOf(401, 404, 410)
            val opens = ended && parseHttp(session.origin)?.let { CompanionClient.ping(it) } in 200..299
            runOnUiThread {
                if (generation != live || isDestroyed) return@runOnUiThread
                val response = result.getOrNull()
                if (response == null) {
                    val status = (result.exceptionOrNull() as? CompanionHttpError)?.status
                    // Over Wi-Fi a 403 is the PC refusing this address (a VPN, another network), not the pairing.
                    if (status in setOf(401, 404, 410) || (status == 403 && usb))
                        return@runOnUiThread showLink(if (opens) Link.UNLINKED else Link.REVOKED)
                    showLink(Link.OFFLINE)
                    handler.postDelayed({ poll(generation) }, 5_000)
                    return@runOnUiThread
                }
                if (!usb) store.learnBluetooth(response)
                showLink(Link.LIVE)
                paintStatus()
                receive(session, response, ack, usb)
                // A pending shortcut makes the PC answer at once: slow down instead of spinning.
                handler.postDelayed({ poll(generation) }, if (response.has("action")) 3_000 else 250)
            }
        }
    }

    private fun receive(session: CompanionSession, response: JSONObject, ack: Long, usb: Boolean) {
        if (store.adopt(store.read(), response, ack) != null) {
            val revision = response.optLong("revision")
            if (usb) LiveUsbPanel.ack = revision else store.acknowledge(revision)
            response.optJSONObject("settings")?.let(device::applyAudio)
            if (dragging) stale = true else render()
            snack(R.string.updated_from_pc)
        }
        val command = response.optJSONObject("action")?.let { panelAction(it.optString("id"), it.optString("kind")) } ?: return
        val tracker = if (usb) LiveUsbPanel.actions else receipts
        if (tracker.alreadyHandled(command)) return
        val opened = if (command.kind == OPEN_COMPANION_SETTINGS) {
            showSettingsList()
            true
        } else runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) }.isSuccess
        val receipt = tracker.record(command, opened)
        if (!usb) store.recordAction(receipt)
        CompanionClient.sendReceipt(session, device.snapshot(), store.displaySettings(store.read()),
            if (usb) LiveUsbPanel.ack else store.ack(), receipt)
    }

    private fun push() {
        val (session, ack) = remote() ?: return
        val state = device.snapshot()
        val settings = store.displaySettings(store.read())
        worker.execute { runCatching { CompanionClient.sync(session, state, settings, ack) } }
    }

    private fun save(key: String, value: Any) {
        if (!store.save(store.read().put(key, value))) return snack(R.string.settings_error)
        push()
    }

    private fun showLink(next: Link) {
        if (link == next) return
        link = next
        paintStatus()
    }

    // Layout

    private fun render() {
        val expanded = isExpandedPanel(resources.configuration.screenWidthDp, resources.configuration.fontScale)
        val ready = ready()
        val split = expanded && ready
        val detail = if (split) page ?: Page.SCREEN else page
        if (shownPage == null && scrolls.size == 1) homeScroll = scrolls[0].scrollY
        val kept = when {
            detail == shownPage -> scrolls.map { it.scrollY }
            detail == null -> listOf(homeScroll)
            split && scrolls.size == 2 -> listOf(scrolls[0].scrollY, 0)
            else -> emptyList()
        }
        shownPage = detail
        scrolls.clear()
        settingsAnchor = null
        statusViews.clear()
        rescan = null
        updateViews.clear()
        updateCard = null
        pageBack.isEnabled = page != null && !split
        val root = LinearLayout(this).apply {
            orientation = if (expanded) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            setBackgroundColor(color(M.attr.colorSurface))
        }
        val fits = mutableListOf<Triple<View, Boolean, Boolean>>()
        // Only the setup header runs under the status bar, everything else scrolls below it.
        val underBar = !ready && (detail == null || expanded)
        fun pane(content: View) = FrameLayout(this).apply { addView(content, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER_HORIZONTAL)) }
        when {
            split -> {
                val left = pane(home(detail))
                val right = pane(pageView(detail!!, back = false))
                fits += Triple(left, false, true)
                fits += Triple(right, false, true)
                root.addView(scroll(left), LinearLayout.LayoutParams(0, -1, 2f))
                root.addView(scroll(right), LinearLayout.LayoutParams(0, -1, 3f))
            }
            detail != null && !expanded || ready -> {
                val single = pane(if (detail != null) pageView(detail, back = true) else home(null))
                fits += Triple(single, false, true)
                root.addView(scroll(single), LinearLayout.LayoutParams(-1, -1))
            }
            else -> {
                val head = setupHead()
                val body = pane(detail?.let { pageView(it, back = true) } ?: setupBody())
                fits += Triple(head, true, false)
                if (expanded) {
                    head.minimumHeight = resources.displayMetrics.heightPixels
                    fits += Triple(body, true, true)
                    root.addView(scroll(head), LinearLayout.LayoutParams(0, -1, 2f))
                    root.addView(scroll(body), LinearLayout.LayoutParams(0, -1, 3f))
                } else {
                    fits += Triple(body, false, true)
                    root.addView(scroll(column().apply { addView(head); addView(body) }), LinearLayout.LayoutParams(-1, -1))
                }
            }
        }
        val base = fits.map { it.first.paddingTop to it.first.paddingBottom }
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(safe.left, if (underBar) 0 else safe.top, safe.right, 0)
            fits.forEachIndexed { index, (fit, top, bottom) ->
                fit.setPadding(fit.paddingLeft, base[index].first + if (top) safe.top else 0,
                    fit.paddingRight, base[index].second + if (bottom) safe.bottom else 0)
            }
            insets
        }
        setContentView(root)
        ViewCompat.requestApplyInsets(root)
        paintStatus()
        paintUpdate()
        root.post {
            if (focusSettings && settingsAnchor != null) {
                focusSettings = false
                var view: View = settingsAnchor!!
                var y = 0
                while (view.parent !is ScrollView) { y += view.top; view = view.parent as View }
                (view.parent as ScrollView).smoothScrollTo(0, y)
            } else if (kept.size == scrolls.size) scrolls.zip(kept).forEach { (view, y) -> view.scrollTo(0, y) }
        }
    }

    private fun openPage(next: Page?) {
        page = next
        render()
    }

    private fun showSettingsList() {
        showSettings = true
        focusSettings = true
        if (!isExpandedPanel(resources.configuration.screenWidthDp, resources.configuration.fontScale)) page = null
        render()
    }

    private fun home(selected: Page?) = Capped(this, dp(640)).apply {
        setPadding(dp(16), dp(16), dp(16), dp(32))
        addView(brand(), full())
        addView(deck(), full(top = 20))
        addView(updateBanner(), full(top = 12))
        addView(navRow(R.drawable.ic_apps, getString(R.string.apps_title), getString(R.string.apps_hint), null) { openApps() }.apply {
            background = pressable(color(M.attr.colorSurfaceContainer), 24)
        }, full(top = 12))
        addView(navRow(R.drawable.ic_keyboard, getString(R.string.input_title), getString(R.string.input_hint), null) { openInput() }.apply {
            background = pressable(color(M.attr.colorSurfaceContainer), 24)
        }, full(top = 12))
        if (store.usageMode() == UsageMode.DEDICATED && store.suggestHome() && !isHomeApp()) addView(column().apply {
            background = rounded(color(M.attr.colorSurfaceContainer), 24)
            setPadding(dp(16), dp(16), dp(16), dp(12))
            addView(text(getString(R.string.usage_home_optional), M.style.TextAppearance_Material3_BodyMedium, muted = true), full())
            addView(tonalButton(R.string.tablet_choose) { enableDedicated() }, wrap(top = 8))
        }, full(top = 12))
        settingsList(this, selected)
    }

    private fun deck() = column().apply {
        val ink = color(M.attr.colorOnPrimaryContainer)
        val card = color(M.attr.colorPrimaryContainer)
        background = rounded(card, 28)
        setPadding(dp(20), dp(20), dp(20), dp(20))
        addView(text(getString(R.string.dashboard_ready), M.style.TextAppearance_Material3_HeadlineSmall).apply {
            setTextColor(ink)
            ViewCompat.setAccessibilityHeading(this, true)
        }, full())
        addView(statusLine(ink), full(top = 8))
        addView(filledButton(R.string.open_dashboard, R.drawable.ic_open) {
            store.dismissHome()
            restorePanel()
        }.apply {
            backgroundTintList = ColorStateList.valueOf(ink)
            setTextColor(card)
            iconTint = ColorStateList.valueOf(card)
            rippleColor = ColorStateList.valueOf(card and 0x33FFFFFF)
            minHeight = dp(56)
        }, full(top = 20))
        rescan = textButton(R.string.scan_qr, R.drawable.ic_scan) { openScanner() }.apply {
            setTextColor(ink)
            iconTint = ColorStateList.valueOf(ink)
        }.also { addView(it, full(top = 8)) }
    }

    private fun statusLine(ink: Int) = LinearLayout(this).apply {
        gravity = Gravity.TOP
        val dot = View(context)
        addView(dot, LinearLayout.LayoutParams(dp(10), dp(10)).apply { topMargin = dp(6); marginEnd = dp(10) })
        val label = text("", M.style.TextAppearance_Material3_BodyMedium).apply {
            setTextColor(ink)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        addView(label, LinearLayout.LayoutParams(0, -2, 1f))
        statusViews += dot to label
    }

    private fun updateBanner() = column().apply {
        background = rounded(color(M.attr.colorSurfaceContainerHigh), 24)
        setPadding(dp(16), dp(16), dp(16), dp(8))
        visibility = View.GONE
        val line = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
        line.addView(well(R.drawable.ic_update, true))
        val status = text("", M.style.TextAppearance_Material3_BodyLarge).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        line.addView(status, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(14) })
        addView(line, full())
        val button = textButton(R.string.update_install) { updateAction() }
        addView(button, LinearLayout.LayoutParams(-2, -2).apply { gravity = Gravity.END; topMargin = dp(4) })
        updateCard = this
        updateViews += status to button
    }

    private fun settingsList(body: LinearLayout, selected: Page?) {
        val title = label(R.string.settings_title)
        body.addView(title, full(top = 28, bottom = 8))
        settingsAnchor = title
        val rows = column()
        Page.entries.forEach { item ->
            if (rows.childCount > 0) divider(rows)
            val current = item == selected
            rows.addView(navRow(item.icon, getString(item.title), getString(item.summary), current) { openPage(item) }.apply {
                background = if (current) rounded(color(M.attr.colorSecondaryContainer), 0) else pressable(Color.TRANSPARENT, 0)
            }, full())
        }
        body.addView(MaterialCardView(this).apply {
            radius = dp(24).toFloat()
            cardElevation = 0f
            strokeWidth = 0
            setCardBackgroundColor(color(M.attr.colorSurfaceContainer))
            addView(rows)
        }, full())
    }

    private fun navRow(@DrawableRes icon: Int, title: String, hint: String, selected: Boolean?, click: () -> Unit) = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = dp(72)
        setPadding(dp(16), dp(12), dp(12), dp(12))
        addView(well(icon, selected == true))
        val labels = column()
        labels.addView(text(title, if (selected == null) M.style.TextAppearance_Material3_TitleMedium else M.style.TextAppearance_Material3_BodyLarge).apply {
            if (selected == true) setTextColor(color(M.attr.colorOnSecondaryContainer))
        })
        labels.addView(text(hint, M.style.TextAppearance_Material3_BodyMedium, muted = selected != true).apply {
            if (selected == true) setTextColor(color(M.attr.colorOnSecondaryContainer))
        }, full(top = 2))
        addView(labels, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(16); marginEnd = dp(8) })
        addView(ImageView(context).apply {
            setImageResource(R.drawable.ic_chevron)
            imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurfaceVariant))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(dp(24), dp(24)))
        isSelected = selected == true
        setOnClickListener { click() }
    }

    private fun well(@DrawableRes icon: Int, strong: Boolean) = FrameLayout(this).apply {
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        background = rounded(color(if (strong) A.attr.colorPrimary else M.attr.colorSurfaceContainerHighest), 20)
        addView(ImageView(context).apply {
            setImageResource(icon)
            imageTintList = ColorStateList.valueOf(color(if (strong) M.attr.colorOnPrimary else M.attr.colorOnSurfaceVariant))
        }, FrameLayout.LayoutParams(dp(22), dp(22), Gravity.CENTER))
        layoutParams = LinearLayout.LayoutParams(dp(40), dp(40))
    }

    private fun pageView(shown: Page, back: Boolean) = Capped(this, dp(640)).apply {
        setPadding(dp(16), dp(8), dp(16), dp(32))
        ViewCompat.setAccessibilityPaneTitle(this, getString(shown.title))
        val bar = LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(64)
        }
        if (back) bar.addView(ImageButton(context).apply {
            setImageResource(R.drawable.ic_back)
            imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurface))
            background = pressable(Color.TRANSPARENT, 24)
            contentDescription = getString(A.string.abc_action_bar_up_description)
            setOnClickListener { openPage(null) }
        }, LinearLayout.LayoutParams(dp(48), dp(48)).apply { marginEnd = dp(8) })
        bar.addView(text(getString(shown.title), M.style.TextAppearance_Material3_HeadlineSmall).apply {
            ViewCompat.setAccessibilityHeading(this, true)
        }, LinearLayout.LayoutParams(0, -2, 1f).apply { if (!back) marginStart = dp(4) })
        addView(bar, full())
        val prefs = store.read()
        when (shown) {
            Page.SCREEN -> screenPage(this, prefs)
            Page.STANDBY -> standbyPage(this, prefs)
            Page.BATTERY -> batteryPage(this, prefs)
            Page.DEVICE -> devicePage(this, prefs)
            Page.CONNECTION -> connectionPage(this)
            Page.ABOUT -> aboutPage(this)
        }
    }

    private fun setupHead() = column().apply {
        setBackgroundColor(color(M.attr.colorSurfaceContainer))
        setPadding(dp(20), dp(16), dp(20), dp(24))
        addView(brand())
        addView(text(getString(R.string.setup_title), M.style.TextAppearance_Material3_HeadlineMedium), full(top = 24))
        addView(text(getString(R.string.setup_intro), M.style.TextAppearance_Material3_BodyLarge, muted = true), full(top = 8))
        addView(meter(1 + (if (configured()) 1 else 0) + (if (store.usageMode() != null) 1 else 0), 4), full(top = 20))
    }

    private fun setupBody() = Capped(this, dp(640)).apply {
        setPadding(dp(16), dp(8), dp(16), dp(32))
        steps(this)
        if (showSettings) settingsList(this, null)
        else addView(textButton(R.string.settings_first) { showSettings = true; render() }, wrap(top = 12))
        addView(textButton(R.string.open_apps, R.drawable.ic_apps) { openApps() }, wrap(top = if (showSettings) 12 else 0))
        addView(textButton(R.string.input_title, R.drawable.ic_keyboard) { openInput() }, wrap())
    }

    private fun paintStatus() {
        val usb = LiveUsbPanel.url != null
        val paired = remote() != null
        val message = when {
            usb -> getString(R.string.status_usb)
            !paired -> getString(R.string.status_address, host())
            link == Link.LIVE && BluetoothTunnel.origin(store.session()) != null -> getString(R.string.status_bluetooth)
            link == Link.LIVE -> getString(R.string.status_live, host())
            link == Link.OFFLINE -> getString(R.string.status_offline, host())
            link == Link.REVOKED -> getString(R.string.status_revoked)
            link == Link.UNLINKED -> getString(R.string.status_unlinked)
            else -> getString(R.string.status_checking, host())
        }
        val tone = when {
            usb || paired && link == Link.LIVE -> ContextCompat.getColor(this, R.color.live)
            paired && link != Link.CHECKING -> color(A.attr.colorError)
            else -> color(M.attr.colorOutline)
        }
        rescan?.visibility = if (!usb && paired && link in setOf(Link.REVOKED, Link.UNLINKED)) View.VISIBLE else View.GONE
        statusViews.forEach { (dot, label) ->
            label.text = message
            dot.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(tone) }
        }
    }

    private fun brand() = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        addView(ImageView(context).apply {
            setImageResource(R.drawable.logo)
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(dp(32), dp(32)))
        addView(text(getString(R.string.app_name), M.style.TextAppearance_Material3_TitleMedium, muted = true).apply {
            setPadding(dp(10), 0, 0, 0)
        })
    }

    private fun meter(done: Int, total: Int) = LinearLayout(this).apply {
        contentDescription = getString(R.string.step_progress, done, total)
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        for (index in 0 until total) {
            addView(View(context).apply {
                background = rounded(if (index < done) color(A.attr.colorPrimary) else color(M.attr.colorOutlineVariant), 3)
            }, LinearLayout.LayoutParams(0, dp(6), 1f).apply { if (index > 0) marginStart = dp(6) })
        }
    }

    // Setup checklist

    private fun steps(body: LinearLayout) {
        val paired = configured()
        step(body, 1, R.string.step_installed, Step.DONE)
        step(body, 2, R.string.step_pair, if (paired) Step.DONE else Step.NOW, if (paired) host() else null) { pairStep(it) }
        val mode = store.usageMode()
        step(body, 3, R.string.step_usage, if (!paired) Step.LATER else Step.NOW, getString(R.string.step_usage_text)) { modeChoices(it, mode) }
        step(body, 4, R.string.step_open, Step.LATER, getString(R.string.step_open_text))
    }

    private fun step(body: LinearLayout, number: Int, @StringRes title: Int, state: Step, detail: String? = null, content: ((LinearLayout) -> Unit)? = null) {
        val row = LinearLayout(this).apply {
            setPadding(dp(12), dp(14), dp(12), dp(14))
            if (state == Step.NOW) background = rounded(color(M.attr.colorSurfaceContainerHigh), 20, color(M.attr.colorOutlineVariant))
        }
        val mark = FrameLayout(this).apply {
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            background = when (state) {
                Step.DONE -> rounded(color(A.attr.colorPrimary), 14)
                Step.NOW -> rounded(Color.TRANSPARENT, 14, color(A.attr.colorPrimary), 2)
                Step.LATER -> rounded(Color.TRANSPARENT, 14, color(M.attr.colorOutlineVariant), 2)
            }
            if (state == Step.DONE) addView(ImageView(context).apply {
                setImageResource(R.drawable.ic_check)
                imageTintList = ColorStateList.valueOf(color(M.attr.colorOnPrimary))
            }, FrameLayout.LayoutParams(dp(18), dp(18), Gravity.CENTER))
            else addView(text(number.toString(), M.style.TextAppearance_Material3_LabelLarge).apply {
                setTextColor(if (state == Step.NOW) color(A.attr.colorPrimary) else color(M.attr.colorOutline))
            }, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        }
        row.addView(mark, LinearLayout.LayoutParams(dp(28), dp(28)).apply { marginEnd = dp(14) })
        val column = column()
        val name = getString(title)
        column.addView(text(name, M.style.TextAppearance_Material3_TitleMedium, muted = state != Step.NOW).apply {
            contentDescription = getString(when (state) {
                Step.DONE -> R.string.step_done
                Step.NOW -> R.string.step_now
                Step.LATER -> R.string.step_later
            }, number, name)
            if (state == Step.LATER) setTextColor(color(M.attr.colorOutline))
            ViewCompat.setAccessibilityHeading(this, true)
        }, full(top = 2))
        if (detail != null && (state != Step.NOW || content == null))
            column.addView(text(detail, M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 4))
        if (state == Step.NOW && content != null) {
            if (detail != null) column.addView(text(detail, M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 4))
            content(column)
        }
        row.addView(column, LinearLayout.LayoutParams(0, -2, 1f))
        body.addView(row, full(top = 4))
    }

    private fun pairStep(column: LinearLayout) {
        column.addView(text(getString(R.string.pair_step_text), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 4))
        if (pairing) {
            column.addView(LinearProgressIndicator(this).apply { isIndeterminate = true }, full(top = 16))
            column.addView(text(getString(R.string.pairing_progress), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 8))
        }
        if (pairingError != 0) column.addView(text(getString(pairingError), M.style.TextAppearance_Material3_BodyMedium).apply {
            setTextColor(color(A.attr.colorError))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }, full(top = 12))
        if (pairingError == R.string.pair_bluetooth_error) column.addView(textButton(R.string.bluetooth_settings, R.drawable.ic_bluetooth) {
            runCatching { startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS)) }
        }, full(top = 4))
        column.addView(filledButton(R.string.scan_qr, R.drawable.ic_scan) { openScanner() }.apply { isEnabled = !pairing }, full(top = 16))
        column.addView(textButton(R.string.enter_address, R.drawable.ic_link) { askAddress() }, full(top = 4))
        column.addView(textButton(R.string.usb_question) { usbHelp() }, full())
    }

    private fun modeChoices(column: LinearLayout, current: UsageMode?) {
        for (mode in listOf(UsageMode.OCCASIONAL, UsageMode.DEDICATED)) {
            val selected = mode == current
            val card = MaterialCardView(this).apply {
                isCheckable = true
                isChecked = selected
                radius = dp(16).toFloat()
                cardElevation = 0f
                strokeWidth = dp(if (selected) 2 else 1)
                strokeColor = if (selected) color(A.attr.colorPrimary) else color(M.attr.colorOutlineVariant)
                setCardBackgroundColor(if (selected) color(M.attr.colorSecondaryContainer) else color(M.attr.colorSurfaceContainerLow))
                checkedIconTint = ColorStateList.valueOf(color(A.attr.colorPrimary))
                setOnClickListener { chooseMode(mode) }
            }
            val inner = column().apply { setPadding(dp(16), dp(14), dp(40), dp(16)) }
            inner.addView(text(getString(if (mode == UsageMode.OCCASIONAL) R.string.usage_occasional else R.string.usage_dedicated),
                M.style.TextAppearance_Material3_TitleMedium))
            inner.addView(text(getString(if (mode == UsageMode.OCCASIONAL) R.string.usage_occasional_text else R.string.usage_dedicated_text),
                M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 4))
            card.addView(inner)
            column.addView(card, full(top = 12))
        }
    }

    private fun chooseMode(mode: UsageMode) {
        if (!store.applyMode(mode)) return snack(R.string.settings_error)
        push()
        render()
        askPermissions()
    }

    // Settings pages, saved as soon as they change

    private fun screenPage(body: LinearLayout, prefs: JSONObject) {
        val display = group(body, null)
        switchRow(display, R.string.immersive, R.string.immersive_hint, "fullScreen", prefs)
        val awake = listOf("system" to R.string.android_timeout, "charging" to R.string.charging, "always" to R.string.always)
        choiceRow(display, R.string.stay_awake, awake.map { getString(it.second) }, awake.indexOfFirst { it.first == prefs.optString("awake") },
            { listOf(R.string.awake_system_hint, R.string.awake_charging_hint, R.string.awake_always_hint)[it] }) { save("awake", awake[it].first) }
        sliderRow(display, R.string.active_brightness, R.string.active_brightness_hint, "activeBrightness", prefs, 5, 100, 1)
        val percent = java.text.NumberFormat.getPercentInstance(androidx.core.os.ConfigurationCompat.getLocales(resources.configuration)[0] ?: java.util.Locale.getDefault())
        choiceRow(display, R.string.dashboard_size, ZOOM_LEVELS.map { percent.format(it / 100.0) }, ZOOM_LEVELS.indexOf(prefs.optInt("zoom")),
            { R.string.dashboard_size_hint }) { save("zoom", ZOOM_LEVELS[it]) }
        val names = mapOf("quality" to R.string.graphics_quality, "normal" to R.string.graphics_normal, "performance" to R.string.graphics_performance)
        choiceRow(display, R.string.graphics, GRAPHICS.map { key -> names[key]?.let(::getString) ?: getString(R.string.graphics_auto, getString(names.getValue(autoGraphics()))) },
            GRAPHICS.indexOf(prefs.optString("graphics")),
            { listOf(R.string.graphics_auto_hint, R.string.graphics_quality_hint, R.string.graphics_normal_hint, R.string.graphics_performance_hint)[it] }) { save("graphics", GRAPHICS[it]) }
    }

    private fun standbyPage(body: LinearLayout, prefs: JSONObject) {
        val idle = group(body, R.string.standby_idle)
        val minutes = intArrayOf(0, 1, 3, 5, 15, 30, 60)
        choiceRow(idle, R.string.dim_after, minutes.map { if (it == 0) getString(R.string.never) else resources.getQuantityString(R.plurals.minutes, it, it) },
            minutes.indexOf(prefs.optInt("idleMinutes")), { R.string.dim_after_hint }) { save("idleMinutes", minutes[it]) }
        sliderRow(idle, R.string.idle_brightness, R.string.idle_brightness_hint, "idleBrightness", prefs, 1, 20, 1)
        val styles = listOf("black", "clock", "page")
        choiceRow(idle, R.string.standby_display, listOf(getString(R.string.oled_black), getString(R.string.moving_clock), getString(R.string.idle_page)),
            styles.indexOf(prefs.optString("idleStyle")),
            { listOf(R.string.idle_black_hint, R.string.idle_clock_hint, R.string.idle_page_hint)[it] }) { save("idleStyle", styles[it]) }
        switchRow(idle, R.string.sleep_idle, R.string.sleep_idle_hint, "sleepIdle", prefs)
        switchRow(idle, R.string.oled_protection, R.string.oled_hint, "oled", prefs)
        val offline = group(body, R.string.standby_offline)
        switchRow(offline, R.string.dim_when_offline, R.string.dim_offline_hint, "dimOffline", prefs)
        switchRow(offline, R.string.sleep_offline, R.string.sleep_offline_hint, "sleepOffline", prefs)
    }

    private fun batteryPage(body: LinearLayout, prefs: JSONObject) {
        val battery = group(body, null)
        val reading = BatteryHealth.get(this).read()
        val summary = row(battery).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.NO_GRAVITY }
        val temp = reading.temperatureDeciC?.let { getString(R.string.battery_temp_value, it / 10.0) } ?: getString(R.string.battery_data_unavailable)
        val state = when (reading.status) {
            android.os.BatteryManager.BATTERY_STATUS_CHARGING -> R.string.battery_state_charging
            android.os.BatteryManager.BATTERY_STATUS_FULL -> R.string.battery_state_full
            android.os.BatteryManager.BATTERY_STATUS_NOT_CHARGING -> R.string.battery_state_not_charging
            android.os.BatteryManager.BATTERY_STATUS_DISCHARGING -> R.string.battery_state_discharging
            else -> R.string.battery_data_unavailable
        }
        summary.addView(text(temp + " · " + getString(state), M.style.TextAppearance_Material3_BodyLarge))
        if (reading.plugged == true && (reading.level ?: 0) >= 95) {
            summary.addView(text(getString(R.string.battery_high_charge_notice), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 4))
        }
        lateinit var floor: View
        switchRow(battery, R.string.battery_protection, R.string.battery_hint, "batteryProtection", prefs) { floor.visibility = if (it) View.VISIBLE else View.GONE }
        floor = sliderRow(battery, R.string.battery_floor, R.string.battery_floor_hint, "batteryFloor", prefs, 5, 95, 5)
        floor.visibility = if (prefs.optBoolean("batteryProtection")) View.VISIBLE else View.GONE
        switchRow(battery, R.string.thermal_protection, R.string.thermal_protection_hint, "thermalProtection", prefs)

        val limit = group(body, R.string.charge_limit_title)
        val guide = when (chargeGuide(Build.MANUFACTURER)) {
            "samsung" -> R.string.charge_guide_samsung
            "google" -> R.string.charge_guide_google
            "lenovo" -> R.string.charge_guide_lenovo
            "asus" -> R.string.charge_guide_asus
            "sony" -> R.string.charge_guide_sony
            else -> R.string.charge_guide_generic
        }
        actionRow(limit, R.string.open_battery_settings, guide) {
            if (!runCatching { startActivity(Intent("android.intent.action.POWER_USAGE_SUMMARY")) }.isSuccess)
                runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) }
        }
        footnote(body, R.string.charge_limit_disclaimer)

        val advanced = group(body, R.string.advanced)
        actionRow(advanced, R.string.external_charge_options, R.string.external_charge_options_hint) { configureChargePlug() }
        actionRow(advanced, R.string.advanced_charge_options, R.string.advanced_charge_options_hint) {
            runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/d4rken-org/amply"))) }
        }
    }

    private fun devicePage(body: LinearLayout, prefs: JSONObject) {
        if (ready()) {
            body.addView(label(R.string.step_usage), full(top = 8, bottom = 0))
            modeChoices(body, store.usageMode())
            val usage = group(body, null)
            switchRow(usage, R.string.auto_open, R.string.auto_open_hint, "autoOpen", prefs)
            switchRow(usage, R.string.pin_dashboard, R.string.pin_hint, "pinScreen", prefs)
            switchRow(usage, R.string.phone_sensors, R.string.phone_sensors_hint, "sensors", prefs)
            if (isHomeApp()) actionRow(usage, R.string.tablet_disable, R.string.tablet_disable_hint) { disableDedicated() }
            else actionRow(usage, R.string.tablet_choose, R.string.tablet_hint) { enableDedicated() }
        }
        val access = group(body, R.string.permissions_title)
        permissions().forEach { permissionRow(access, it.title, it.hint, it.granted, it.grant) }
    }

    private fun connectionPage(body: LinearLayout) {
        val connection = group(body, null)
        row(connection).addView(statusLine(color(M.attr.colorOnSurface)), full())
        actionRow(connection, R.string.scan_again, R.string.scan_again_hint) { openScanner() }
        actionRow(connection, R.string.enter_address, null) { askAddress() }
        actionRow(connection, R.string.usb_question, null) { usbHelp() }
        if (store.session() != null && store.knowsBluetooth()) switchRow(connection, R.string.bluetooth_fallback, R.string.bluetooth_fallback_hint,
            store.bluetoothOn()) { on ->
            store.setBluetoothOn(on)
            if (on) bluetooth.ask() else BluetoothTunnel.close()
        }
        if (store.session() != null) actionRow(connection, R.string.forget_pairing, R.string.forget_help) { forget() }
    }

    private fun aboutPage(body: LinearLayout) {
        val app = group(body, null)
        val languages = listOf("") + LANGUAGES
        choiceRow(app, R.string.language, languages.map { if (it.isEmpty()) getString(R.string.language_device) else languageName(it) },
            languages.indexOf(appLanguage()).coerceAtLeast(0), { R.string.language_hint }) { setAppLanguage(languages[it]) }
        val update = row(app).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.NO_GRAVITY }
        update.addView(text(getString(R.string.update_version, BuildConfig.VERSION_NAME), M.style.TextAppearance_Material3_BodyLarge))
        val status = text("", M.style.TextAppearance_Material3_BodyMedium, muted = true).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        update.addView(status, full(top = 2))
        val button = textButton(R.string.update_check) { updateAction() }
        update.addView(button, wrap().apply { marginStart = -dp(12) })
        updateViews += status to button
        suggestionSettings(body)
    }

    private fun openApps() {
        startActivity(Intent(this, AppDrawerActivity::class.java))
    }

    private fun openInput() {
        startActivity(Intent(this, InputActivity::class.java))
    }

    private fun paintUpdate() {
        val available = updates.result?.getOrNull()
        val message = when {
            updates.downloading -> getString(R.string.update_downloading)
            updates.checking -> getString(R.string.update_checking)
            installFailed -> getString(R.string.update_install_failed)
            available != null -> getString(R.string.update_available, available.versionName)
            updates.result?.isFailure == true -> getString(R.string.update_check_failed)
            updates.result != null -> getString(R.string.update_current)
            else -> ""
        }
        updateViews.forEach { (status, button) ->
            status.text = message
            status.visibility = if (message.isEmpty()) View.GONE else View.VISIBLE
            button.isEnabled = !updates.checking && !updates.downloading
            button.setText(if (available == null) R.string.update_check else R.string.update_install)
        }
        updateCard?.visibility = if (available != null) View.VISIBLE else View.GONE
    }

    private fun canInstallPackages() = Build.VERSION.SDK_INT < 26 || packageManager.canRequestPackageInstalls()

    @SuppressLint("InlinedApi")
    private fun updateAction() {
        installFailed = false
        val release = updates.result?.getOrNull()
        if (release == null) {
            updates.check(manual = true) { if (resumed) paintUpdate() }
        } else if (canInstallPackages()) {
            installUpdate(release)
        } else {
            val settings = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.fromParts("package", packageName, null))
            installFailed = runCatching { allowUpdates.launch(settings) }.isFailure
        }
        paintUpdate()
    }

    private fun installUpdate(release: CompanionRelease) {
        updates.download(release) { result ->
            if (isDestroyed) return@download
            installFailed = result.isFailure
            if (resumed) {
                result.getOrNull()?.let { file ->
                    installFailed = runCatching { startActivity(updates.installer(file)) }.isFailure
                }
                paintUpdate()
            }
        }
        paintUpdate()
    }

    private fun configureChargePlug() {
        val local = ChargeControlStore(this)
        val saved = local.read()
        val frame = column().apply { setPadding(dp(24), dp(8), dp(24), 0) }
        fun field(title: Int, value: String, numeric: Boolean): TextInputEditText {
            val edit = TextInputEditText(this).apply {
                inputType = if (numeric) InputType.TYPE_CLASS_NUMBER else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
                isSingleLine = true
                setText(value)
            }
            frame.addView(TextInputLayout(this, null, M.attr.textInputOutlinedStyle).apply {
                hint = getString(title)
                addView(edit)
            }, full(top = 8))
            return edit
        }
        val address = field(R.string.plug_address, saved?.address.orEmpty(), false)
        val low = field(R.string.plug_low, (saved?.low ?: 40).toString(), true)
        val high = field(R.string.plug_high, (saved?.high ?: 70).toString(), true)
        val dialog = MaterialAlertDialogBuilder(this)
            .setTitle(R.string.external_charge_options)
            .setMessage(R.string.plug_setup_warning)
            .setView(frame)
            .setNegativeButton(android.R.string.cancel, null)
            .setNeutralButton(R.string.plug_disable) { _, _ -> local.clear(); render() }
            .setPositiveButton(R.string.plug_validate, null).create()
        dialog.setOnShowListener {
            val button = dialog.getButton(AlertDialog.BUTTON_POSITIVE)
            button.setOnClickListener {
                val ip = privatePlugAddress(address.text?.toString().orEmpty())
                val from = low.text?.toString()?.toIntOrNull()
                val to = high.text?.toString()?.toIntOrNull()
                if (ip == null || from == null || to == null || !validChargeWindow(from, to)) {
                    address.error = getString(R.string.plug_invalid)
                    return@setOnClickListener
                }
                button.isEnabled = false
                dialog.getButton(AlertDialog.BUTTON_NEUTRAL).isEnabled = false
                worker.execute {
                    val result = runCatching { ShellyRpc.validate(ip, from, to) }.getOrNull()
                    runOnUiThread {
                        if (isDestroyed || !dialog.isShowing) return@runOnUiThread
                        button.isEnabled = true
                        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).isEnabled = true
                        if (result == null) address.error = getString(R.string.plug_validation_failed)
                        else {
                            local.save(result)
                            dialog.dismiss()
                            render()
                            snack(R.string.plug_configured)
                        }
                    }
                }
            }
        }
        dialog.show()
    }

    private fun suggestionSettings(body: LinearLayout) {
        val section = group(body, R.string.suggestions)
        val content = column().apply { setPadding(dp(16), dp(12), dp(16), dp(12)) }
        content.addView(text(getString(R.string.suggestion_privacy), M.style.TextAppearance_Material3_BodySmall, muted = true), full(bottom = 12))
        val input = TextInputEditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            minLines = 3
            maxLines = 6
            gravity = Gravity.TOP
            filters = arrayOf(android.text.InputFilter.LengthFilter(SuggestionClient.MAX_LENGTH))
            setText(suggestionDraft)
            isEnabled = !suggestionSending
        }
        val field = TextInputLayout(this, null, M.attr.textInputOutlinedStyle).apply {
            hint = getString(R.string.suggestion_hint)
            boxBackgroundMode = TextInputLayout.BOX_BACKGROUND_OUTLINE
            isCounterEnabled = true
            counterMaxLength = SuggestionClient.MAX_LENGTH
            addView(input)
        }
        content.addView(field, full())
        val send = filledButton(R.string.suggestion_send) {
            val message = suggestionDraft.trim()
            if (suggestionSending || message.isBlank()) return@filledButton
            suggestionSending = true
            input.isEnabled = false
            render()
            worker.execute {
                val result = runCatching { SuggestionClient.send(applicationContext, message) }.getOrDefault(SuggestionClient.Sent(0))
                val status = result.status
                runOnUiThread {
                    if (isDestroyed) return@runOnUiThread
                    suggestionSending = false
                    if (status == 200) suggestionDraft = ""
                    render()
                    snack(when (status) {
                        200 -> if (result.ticket) R.string.feedback_sent_with_inbox else R.string.suggestion_sent
                        429 -> R.string.suggestion_rate_limit
                        else -> R.string.suggestion_error
                    })
                }
            }
        }.apply { isEnabled = !suggestionSending && suggestionDraft.isNotBlank() }
        input.doAfterTextChanged {
            suggestionDraft = it?.toString().orEmpty()
            send.isEnabled = !suggestionSending && suggestionDraft.isNotBlank()
        }
        content.addView(send, full(top = 8))
        fun paintInbox(button: MaterialButton) {
            button.text = if (feedbackUnread > 0) getString(R.string.feedback_inbox_count, feedbackUnread)
            else getString(R.string.feedback_inbox)
        }
        lateinit var inbox: MaterialButton
        inbox = textButton(R.string.feedback_inbox) {
            FeedbackDialog(this, feedbackWorker) { unread ->
                feedbackUnread = unread
                paintInbox(inbox)
            }.show()
        }
        paintInbox(inbox)
        content.addView(inbox, full())
        val now = android.os.SystemClock.elapsedRealtime()
        if (feedbackChecked == 0L || now - feedbackChecked > 60_000L) {
            feedbackChecked = now
            feedbackWorker.execute {
                val unread = runCatching { SuggestionClient.inbox(applicationContext).count { it.unread } }.getOrNull()
                runOnUiThread {
                    if (!isDestroyed && unread != null) {
                        feedbackUnread = unread
                        paintInbox(inbox)
                    }
                }
            }
        }
        section.addView(content, full())
    }

    private fun label(@StringRes title: Int) = text(getString(title), M.style.TextAppearance_Material3_LabelLarge).apply {
        setTextColor(color(A.attr.colorPrimary))
        setPadding(dp(4), 0, dp(4), 0)
        ViewCompat.setAccessibilityHeading(this, true)
    }

    private fun footnote(body: LinearLayout, @StringRes message: Int) =
        body.addView(text(getString(message), M.style.TextAppearance_Material3_BodySmall, muted = true).apply {
            setPadding(dp(4), 0, dp(4), 0)
        }, full(top = 8))

    private fun group(body: LinearLayout, @StringRes title: Int?): LinearLayout {
        val section = column()
        if (title != null) section.addView(label(title), full(bottom = 8))
        val card = MaterialCardView(this).apply {
            radius = dp(24).toFloat()
            cardElevation = 0f
            strokeWidth = 0
            setCardBackgroundColor(color(M.attr.colorSurfaceContainer))
        }
        val rows = column()
        card.addView(rows)
        section.addView(card)
        body.addView(section, full(top = if (body.childCount <= 1) 8 else 28))
        return rows
    }

    private fun row(rows: LinearLayout) = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = dp(64)
        setPadding(dp(16), dp(14), dp(16), dp(14))
        if (rows.childCount > 0) divider(rows)
        rows.addView(this, full())
    }

    private fun divider(rows: LinearLayout) = rows.addView(View(this).apply {
        setBackgroundColor(color(M.attr.colorOutlineVariant))
    }, LinearLayout.LayoutParams(-1, dp(1)).apply { marginStart = dp(16); marginEnd = dp(16) })

    private fun labels(@StringRes title: Int, hint: String?): Pair<LinearLayout, TextView?> {
        val column = column()
        column.addView(text(getString(title), M.style.TextAppearance_Material3_BodyLarge))
        val hintView = hint?.let { text(it, M.style.TextAppearance_Material3_BodyMedium, muted = true) }
        hintView?.let { column.addView(it, full(top = 2)) }
        return column to hintView
    }

    private fun switchRow(rows: LinearLayout, @StringRes title: Int, @StringRes hint: Int, key: String, prefs: JSONObject,
                          changed: ((Boolean) -> Unit)? = null) = switchRow(rows, title, hint, prefs.optBoolean(key)) { on ->
        save(key, on)
        if (key == "pinScreen" && !on) unpin()
        changed?.invoke(on)
    }

    private fun switchRow(rows: LinearLayout, @StringRes title: Int, @StringRes hint: Int, on: Boolean, changed: (Boolean) -> Unit) {
        val row = row(rows)
        row.addView(labels(title, getString(hint)).first, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(16) })
        val toggle = MaterialSwitch(this).apply {
            isChecked = on
            isClickable = false
            isFocusable = false
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        row.addView(toggle)
        row.background = ripple()
        row.setOnClickListener {
            toggle.toggle()
            changed(toggle.isChecked)
        }
        row.accessibilityDelegate = object : View.AccessibilityDelegate() {
            override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfo) {
                super.onInitializeAccessibilityNodeInfo(host, info)
                info.className = "android.widget.Switch"
                info.isCheckable = true
                info.isChecked = toggle.isChecked
            }
        }
    }

    private fun choiceRow(rows: LinearLayout, @StringRes title: Int, options: List<String>, selected: Int,
                          hint: (Int) -> Int, picked: (Int) -> Unit) {
        var current = selected.coerceIn(options.indices)
        val row = row(rows)
        val (labels, hintView) = labels(title, getString(hint(current)))
        val value = text(options[current], M.style.TextAppearance_Material3_BodyMedium).apply { setTextColor(color(A.attr.colorPrimary)) }
        labels.addView(value, 1, full(top = 2))
        row.addView(labels, LinearLayout.LayoutParams(0, -2, 1f))
        row.addView(ImageView(this).apply {
            setImageResource(R.drawable.ic_chevron)
            imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurfaceVariant))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(dp(24), dp(24)).apply { marginStart = dp(12) })
        row.background = ripple()
        row.setOnClickListener {
            MaterialAlertDialogBuilder(this).setTitle(title)
                .setSingleChoiceItems(options.toTypedArray(), current) { dialog, index ->
                    dialog.dismiss()
                    current = index
                    value.text = options[index]
                    hintView?.text = getString(hint(index))
                    picked(index)
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    private fun sliderRow(rows: LinearLayout, @StringRes title: Int, @StringRes hint: Int, key: String, prefs: JSONObject,
                          from: Int, to: Int, step: Int): View {
        val row = row(rows).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.NO_GRAVITY }
        val start = (((prefs.optInt(key) - from) / step.toFloat()).roundToInt() * step + from).coerceIn(from, to)
        val caption = text(getString(title, start), M.style.TextAppearance_Material3_BodyLarge)
        row.addView(caption, full())
        row.addView(text(getString(hint), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 2))
        val slider = Slider(this).apply {
            valueFrom = from.toFloat()
            valueTo = to.toFloat()
            stepSize = step.toFloat()
            isTickVisible = false
            value = start.toFloat()
            contentDescription = getString(title, start)
            setLabelFormatter { "${it.roundToInt()}%" }
        }
        val saveLater = Runnable {
            pendingSave = null
            save(key, slider.value.roundToInt())
        }
        slider.addOnChangeListener { _, value, fromUser ->
            caption.text = getString(title, value.roundToInt())
            slider.contentDescription = caption.text
            if (fromUser) {
                handler.removeCallbacks(saveLater)
                handler.postDelayed(saveLater, 400)
                pendingSave = saveLater
            }
        }
        slider.addOnSliderTouchListener(object : Slider.OnSliderTouchListener {
            override fun onStartTrackingTouch(slider: Slider) { dragging = true }
            override fun onStopTrackingTouch(slider: Slider) {
                dragging = false
                if (stale) handler.post { stale = false; render() }
            }
        })
        row.addView(slider, full(top = 4))
        return row
    }

    private fun actionRow(rows: LinearLayout, @StringRes title: Int, @StringRes hint: Int?, click: () -> Unit) {
        val row = row(rows)
        row.addView(labels(title, hint?.let(::getString)).first, LinearLayout.LayoutParams(0, -2, 1f))
        row.addView(ImageView(this).apply {
            setImageResource(R.drawable.ic_chevron)
            imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurfaceVariant))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(dp(24), dp(24)).apply { marginStart = dp(12) })
        row.background = ripple()
        row.setOnClickListener { click() }
    }

    // Permissions: the camera scans the pairing code, Do Not Disturb access lets the PC set the phone to silent.

    private fun cameraAllowed() = ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    private fun appDetails() {
        runCatching { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))) }
    }

    private fun askCamera() {
        val appPrefs = getSharedPreferences(APP_PREFS, MODE_PRIVATE)
        // Once refused for good, Android no longer shows its prompt: only the app's own settings page can grant it.
        if (appPrefs.getBoolean("cameraAsked", false) && !ActivityCompat.shouldShowRequestPermissionRationale(this, Manifest.permission.CAMERA)) return appDetails()
        appPrefs.edit().putBoolean("cameraAsked", true).apply()
        camera.launch(Manifest.permission.CAMERA)
    }

    // Android lets an app turn the screen on unless its owner switched that off under Special app access.
    private fun screenOnAllowed(): Boolean {
        if (Build.VERSION.SDK_INT < 34) return true
        val mode = runCatching {
            getSystemService(AppOpsManager::class.java).unsafeCheckOpNoThrow("android:turn_screen_on", Process.myUid(), packageName)
        }.getOrDefault(AppOpsManager.MODE_ALLOWED)
        return mode == AppOpsManager.MODE_ALLOWED || (mode == AppOpsManager.MODE_DEFAULT &&
            checkSelfPermission(Manifest.permission.TURN_SCREEN_ON) == PackageManager.PERMISSION_GRANTED)
    }

    private fun backgroundAllowed() = Build.VERSION.SDK_INT < 23 || ContextCompat.getSystemService(this, PowerManager::class.java)?.isIgnoringBatteryOptimizations(packageName) != false

    @Suppress("BatteryLife")
    private fun askBackground() {
        listOf(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.fromParts("package", packageName, null)),
            Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)).firstOrNull { runCatching { startActivity(it) }.isSuccess }
    }

    private class Permission(val key: String, @StringRes val title: Int, @StringRes val hint: Int, val granted: Boolean, val grant: () -> Unit)

    // What the current way of using this device needs. A dedicated screen also waits for the PC with its display off.
    private fun permissions(): List<Permission> {
        val dedicated = store.usageMode() == UsageMode.DEDICATED
        return listOfNotNull(
            Permission("camera", R.string.permission_camera, R.string.permission_camera_hint, cameraAllowed()) { askCamera() },
            Permission("dnd", R.string.permission_dnd, R.string.permission_dnd_hint, device.dndAllowed()) { device.askDndAccess() }.takeIf { Build.VERSION.SDK_INT >= 23 },
            Permission("screen", R.string.permission_screen, R.string.permission_screen_hint, screenOnAllowed()) { appDetails() }.takeIf { dedicated },
            Permission("background", R.string.permission_background, R.string.permission_background_hint, backgroundAllowed()) { askBackground() }.takeIf { dedicated && Build.VERSION.SDK_INT >= 23 },
        )
    }

    // Each Android screen brings the app back to the front, which opens the next one.
    private fun grantNext() {
        val next = toGrant.firstOrNull()
        if (next == null) {
            if (openAfterGrants) openOnLaunch()
            openAfterGrants = false
            return
        }
        toGrant = toGrant.drop(1)
        if (!next.granted) next.grant() else grantNext()
    }

    /** Asks once for each missing permission: one that was refused is not asked again, its row stays in the settings. */
    private fun askPermissions(thenOpen: Boolean = false): Boolean {
        val appPrefs = getSharedPreferences(APP_PREFS, MODE_PRIVATE)
        val asked = appPrefs.getStringSet("askedPermissions", null)
            ?: if (appPrefs.getBoolean("permissionsAsked", false)) setOf("camera", "dnd") else emptySet()
        val missing = permissions().filter { !it.granted && it.key !in asked }
        if (missing.isEmpty()) return false
        appPrefs.edit().putStringSet("askedPermissions", asked + missing.map { it.key }).apply()
        MaterialAlertDialogBuilder(this).setTitle(R.string.permissions_title)
            .setMessage(missing.joinToString("\n\n") { getString(it.title) + "\n" + getString(it.hint) })
            .setNegativeButton(R.string.not_now) { _, _ -> if (thenOpen) openOnLaunch() }
            .setOnCancelListener { if (thenOpen) openOnLaunch() }
            .setPositiveButton(R.string.permission_allow) { _, _ ->
                toGrant = missing
                openAfterGrants = thenOpen
                grantNext()
            }.show()
        return true
    }

    private fun permissionRow(rows: LinearLayout, @StringRes title: Int, @StringRes hint: Int, granted: Boolean, grant: () -> Unit) {
        val row = row(rows)
        row.addView(labels(title, getString(hint)).first, LinearLayout.LayoutParams(0, -2, 1f))
        row.addView(text(getString(if (granted) R.string.permission_granted else R.string.permission_allow),
            M.style.TextAppearance_Material3_LabelLarge, muted = granted).apply {
            if (!granted) setTextColor(color(A.attr.colorPrimary))
        }, LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(12) })
        if (granted) return
        row.background = ripple()
        row.setOnClickListener { grant() }
    }

    // Pairing and connection

    private fun openScanner() {
        scan.launch(Intent(this, QrScanActivity::class.java))
    }

    private fun usbHelp() {
        MaterialAlertDialogBuilder(this).setTitle(R.string.usb_connection).setMessage(R.string.usb_connection_help)
            .setNegativeButton(R.string.close, null)
            .setPositiveButton(R.string.developer_settings) { _, _ -> openDeveloperSettings() }.show()
    }

    // Developer options only exist once Build number was tapped, so start from About phone until then.
    private fun openDeveloperSettings() {
        val enabled = Settings.Global.getInt(contentResolver, Settings.Global.DEVELOPMENT_SETTINGS_ENABLED, 0) == 1
        val screens = listOfNotNull(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS.takeIf { enabled },
            Settings.ACTION_DEVICE_INFO_SETTINGS, Settings.ACTION_SETTINGS)
        screens.firstOrNull { runCatching { startActivity(Intent(it)) }.isSuccess }
    }

    private fun unpin() {
        val manager = ContextCompat.getSystemService(this, ActivityManager::class.java)!!
        if (manager.lockTask() == ActivityManager.LOCK_TASK_MODE_PINNED) runCatching { stopLockTask() }
    }

    private fun forget() {
        MaterialAlertDialogBuilder(this).setTitle(R.string.forget_pairing).setMessage(R.string.forget_help)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.forget_pairing) { _, _ ->
                store.forget()
                LiveUsbPanel.clear()
                store.save(store.read().put("address", ""))
                link = Link.CHECKING
                render()
            }.show()
    }

    private fun askAddress() {
        val prefs = store.read()
        val input = TextInputEditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            isSingleLine = true
            setText(prefs.optString("address"))
        }
        val field = TextInputLayout(this, null, M.attr.textInputOutlinedStyle).apply {
            hint = getString(R.string.screen_address)
            placeholderText = "http://192.168.1.20:47615/"
            addView(input)
        }
        val frame = FrameLayout(this).apply {
            setPadding(dp(24), dp(8), dp(24), 0)
            addView(field)
        }
        val dialog = MaterialAlertDialogBuilder(this)
            .setTitle(R.string.enter_address)
            .setMessage(R.string.address_help)
            .setView(frame)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.connect_action, null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val value = input.text.toString().trim()
                pairingLink(value)?.let {
                    dialog.dismiss()
                    return@setOnClickListener confirmPairing(it)
                }
                val address = lanScreenUrl(if ("://" in value) value else "http://$value")
                if (address == null) field.error = getString(R.string.address_error)
                else if (store.save(prefs.put("address", address))) {
                    if (store.session()?.origin != address) store.forget()
                    LiveUsbPanel.clear()
                    dialog.dismiss()
                    render()
                }
            }
        }
        dialog.show()
    }

    private fun confirmPairing(link: PairingLink) {
        MaterialAlertDialogBuilder(this).setTitle(R.string.pair_title)
            .setMessage(if (link.bluetooth != null) getString(R.string.pair_bluetooth) else getString(R.string.pair_host, Uri.parse(link.origin).authority ?: link.origin))
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.pair_now) { _, _ ->
                if (link.bluetooth == null) pair(link)
                else {
                    pairAfter = link
                    bluetooth.ask()
                }
            }
            .show()
    }

    private fun pair(target: PairingLink) {
        if (pairing) return
        pairing = true
        pairingError = 0
        render()
        val previous = store.session()?.takeIf { it.origin == target.origin }?.token
        worker.execute {
            val result = runCatching { if (target.bluetooth == null) CompanionClient.pair(target, previous) else BluetoothTunnel.pair(this, target, previous) }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                pairing = false
                val session = result.getOrNull()
                if (session != null && store.pair(session)) {
                    Log.i(COMPANION_LOG, "Pairing completed")
                    target.bluetooth?.let(store::saveBluetoothPc)
                    LiveUsbPanel.clear()
                    link = Link.CHECKING
                    render()
                    startLive()
                    snack(getString(R.string.paired_with, host()))
                } else {
                    val refused = result.exceptionOrNull() is TunnelRefused || (result.exceptionOrNull() as? CompanionHttpError)?.status in setOf(400, 401, 403, 404, 410)
                    Log.i(COMPANION_LOG, if (refused) "Pairing expired or refused" else "Pairing unavailable")
                    pairingError = if (refused) R.string.pair_code_error else if (target.bluetooth != null) R.string.pair_bluetooth_error else R.string.pair_network_error
                    render()
                }
            }
        }
    }

    private fun homeAlias() = ComponentName(packageName, "$packageName.TabletHome")

    private fun enableDedicated() {
        MaterialAlertDialogBuilder(this).setTitle(R.string.tablet_title).setMessage(R.string.tablet_confirm)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.tablet_choose) { _, _ ->
                packageManager.setComponentEnabledSetting(homeAlias(), PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP)
                val chooser = if (Build.VERSION.SDK_INT >= 29) getSystemService(RoleManager::class.java)
                    ?.takeIf { it.isRoleAvailable(RoleManager.ROLE_HOME) }?.createRequestRoleIntent(RoleManager.ROLE_HOME) else null
                runCatching { homeRole.launch(chooser ?: Intent(Settings.ACTION_HOME_SETTINGS)) }.onFailure { disableDedicated(false) }
            }.show()
    }

    private fun disableDedicated(openSettings: Boolean = true) {
        packageManager.setComponentEnabledSetting(homeAlias(), PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP)
        render()
        if (openSettings) runCatching { startActivity(Intent(Settings.ACTION_HOME_SETTINGS)) }
    }

    private fun routeUsb(incoming: Intent): Boolean {
        val requested = runCatching { incoming.getStringExtra(PANEL_URL) }.getOrNull() ?: return false
        val ticket = runCatching { incoming.getStringExtra(COMPANION_TICKET) }.getOrNull()
            ?.takeIf { it.matches(Regex("[A-Za-z0-9_-]{20,128}")) }
        incoming.removeExtra(PANEL_URL)
        incoming.removeExtra(COMPANION_TICKET)
        val address = usbScreenUrl(requested) ?: return true
        usbPrompt?.dismiss()
        // Recents replays the original intent and its old link: that one goes through the prompt again.
        if (incoming.component?.className?.endsWith(".UsbWake") == true &&
            incoming.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY == 0) {
            LiveUsbPanel.clear()
            openPanel(address, ticket)
            return true
        }
        usbPrompt = MaterialAlertDialogBuilder(this)
            .setTitle(R.string.usb_title)
            .setMessage(R.string.usb_body)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.open_dashboard) { _, _ ->
                LiveUsbPanel.clear()
                openPanel(address, ticket)
            }
            .show()
        return true
    }

    private fun restorePanel(): Boolean {
        if (LiveUsbPanel.url != null) {
            leaving = true
            startActivity(Intent(this, PanelActivity::class.java).putExtra(RESTORE_USB, true))
            return true
        }
        val address = store.read().optString("address")
        if (address.isEmpty()) return false
        openPanel(address)
        return true
    }

    private fun openPanel(address: String, ticket: String? = null) {
        leaving = true
        startActivity(Intent(this, PanelActivity::class.java).putExtra(PANEL_URL, address).apply {
            if (ticket != null) putExtra(COMPANION_TICKET, ticket)
        })
    }

    // View helpers

    private class Capped(context: Context, private val cap: Int) : LinearLayout(context) {
        init { orientation = VERTICAL }
        override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
            val width = MeasureSpec.getSize(widthMeasureSpec)
            super.onMeasure(if (width > cap) MeasureSpec.makeMeasureSpec(cap, MeasureSpec.EXACTLY) else widthMeasureSpec, heightMeasureSpec)
        }
    }

    private fun scroll(content: View) = ScrollView(this).apply {
        isFillViewport = true
        clipToPadding = false
        addView(content)
        scrolls += this
    }

    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

    private fun text(value: String, @StyleRes style: Int, muted: Boolean = false) = TextView(this).apply {
        TextViewCompat.setTextAppearance(this, style)
        text = value
        setTextColor(color(if (muted) M.attr.colorOnSurfaceVariant else M.attr.colorOnSurface))
    }

    private fun filledButton(@StringRes title: Int, @DrawableRes icon: Int? = null, click: () -> Unit) = MaterialButton(this).apply {
        setText(title)
        icon?.let { setIconResource(it) }
        iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START
        insetTop = 0
        insetBottom = 0
        minHeight = dp(52)
        setOnClickListener { click() }
    }

    private fun tonalButton(@StringRes title: Int, click: () -> Unit) =
        MaterialButton(this, null, M.attr.materialButtonTonalStyle).apply {
            setText(title)
            setOnClickListener { click() }
        }

    private fun textButton(@StringRes title: Int, @DrawableRes icon: Int? = null, click: () -> Unit) =
        MaterialButton(this, null, A.attr.borderlessButtonStyle).apply {
            setText(title)
            icon?.let { setIconResource(it) }
            iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START
            minHeight = dp(48)
            setOnClickListener { click() }
        }

    private fun snack(@StringRes message: Int) = snack(getString(message))

    private fun snack(message: String) {
        val anchor = findViewById<View>(android.R.id.content) ?: return
        Snackbar.make(anchor, message, Snackbar.LENGTH_SHORT).show()
    }

    private fun pressable(fill: Int, radius: Int): Drawable {
        val mask = rounded(Color.WHITE, radius)
        val ring = StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_focused), rounded(Color.TRANSPARENT, radius, color(A.attr.colorPrimary), 2))
        }
        return LayerDrawable(arrayOf(RippleDrawable(ColorStateList.valueOf(color(A.attr.colorControlHighlight)), rounded(fill, radius), mask), ring))
    }

    private fun ripple() = TypedValue().let {
        theme.resolveAttribute(android.R.attr.selectableItemBackground, it, true)
        getDrawable(it.resourceId)
    }

    private fun rounded(fill: Int, radius: Int, stroke: Int? = null, width: Int = 1) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = dp(radius).toFloat()
        if (stroke != null) setStroke(dp(width), stroke)
    }

    private fun color(@AttrRes attr: Int) = MaterialColors.getColor(this, attr, Color.MAGENTA)

    private fun full(top: Int = 0, bottom: Int = 0) = LinearLayout.LayoutParams(-1, -2).apply {
        topMargin = dp(top)
        bottomMargin = dp(bottom)
    }

    private fun wrap(top: Int = 0) = LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(top) }

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()
}

internal const val SETTINGS_ACTION = "com.dashhub.companion.SETTINGS"
internal const val UPDATE_ACTION = "com.dashhub.companion.UPDATE"
