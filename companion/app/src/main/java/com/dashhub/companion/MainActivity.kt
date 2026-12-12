package com.dashhub.companion

import android.Manifest
import android.app.ActivityManager
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.InputType
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.accessibility.AccessibilityNodeInfo
import android.view.animation.DecelerateInterpolator
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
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
    private var statusDot: View? = null
    private var statusText: TextView? = null
    private var suggestionDraft = ""
    private var suggestionSending = false
    private val updates by lazy { CompanionUpdates.get(this) }
    private var updateButton: MaterialButton? = null
    private var updateStatus: TextView? = null
    private var installFailed = false
    private var resumed = false

    private enum class Link { CHECKING, LIVE, OFFLINE, REVOKED }
    private enum class Step { DONE, NOW, LATER }

    private val scan = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == RESULT_OK) result.data?.getStringExtra("qr")?.let(::pairingLink)?.let(::confirmPairing)
    }
    private var dndNext = false
    private val camera = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (dndNext && !device.dndAllowed()) device.askDndAccess()
        dndNext = false
        render()
    }

    private val homeRole = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (!homeEnabled()) disableDedicated(false) else store.dismissHome()
        render()
    }
    private val allowUpdates = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (packageManager.canRequestPackageInstalls()) {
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
        showSettings = savedInstanceState?.getBoolean("settings") ?: (intent.action == SETTINGS_ACTION)
        focusSettings = savedInstanceState == null && intent.action == SETTINGS_ACTION
        render()
        if (savedInstanceState != null || routeUsb(intent) || intent.action == SETTINGS_ACTION) return
        if (configured() && (intent.hasCategory(Intent.CATEGORY_HOME) || autoOpen())) restorePanel()
        else askPermissionsOnce()
    }

    private fun autoOpen() = store.read().optBoolean("autoOpen") && store.usageMode() != null

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("settings", showSettings)
        super.onSaveInstanceState(outState)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (routeUsb(intent)) return
        if (intent.action == SETTINGS_ACTION) {
            showSettings = true
            focusSettings = true
            render()
        } else if ((intent.hasCategory(Intent.CATEGORY_HOME) || (intent.hasCategory(Intent.CATEGORY_LAUNCHER) && autoOpen()))
            && configured() && !restorePanel()) render()
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        render()
        startLive()
        updates.check { if (resumed) paintUpdate() }
        paintUpdate()
    }

    override fun onPause() {
        resumed = false
        live++
        pendingSave?.run()
        handler.removeCallbacksAndMessages(null)
        super.onPause()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        render()
    }

    override fun onDestroy() {
        usbPrompt?.dismiss()
        worker.shutdownNow()
        poller.shutdownNow()
        super.onDestroy()
    }

    // State

    private fun configured() = LiveUsbPanel.url != null || store.read().optString("address").isNotEmpty()

    private fun ready() = configured() && store.usageMode() != null

    private fun remote(): Triple<CompanionSession, Long, Boolean>? =
        LiveUsbPanel.management?.let { Triple(it, LiveUsbPanel.ack, true) }
            ?: store.session()?.let { Triple(it, store.ack(), false) }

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
            runOnUiThread {
                if (generation != live || isDestroyed) return@runOnUiThread
                val response = result.getOrNull()
                if (response == null) {
                    val status = (result.exceptionOrNull() as? CompanionHttpError)?.status
                    if (status in setOf(401, 403, 404, 410)) return@runOnUiThread showLink(Link.REVOKED)
                    showLink(Link.OFFLINE)
                    handler.postDelayed({ poll(generation) }, 5_000)
                    return@runOnUiThread
                }
                showLink(Link.LIVE)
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
            showSettings = true
            focusSettings = true
            render()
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
        val kept = scrolls.map { it.scrollY }
        scrolls.clear()
        settingsAnchor = null
        statusDot = null
        statusText = null
        updateButton = null
        updateStatus = null
        val expanded = isExpandedPanel(resources.configuration.screenWidthDp, resources.configuration.fontScale)
        val ready = ready()
        val head = header(ready)
        val body = Capped(this, dp(640)).apply { setPadding(dp(16), dp(8), dp(16), dp(32)) }
        if (ready) settings(body) else {
            steps(body)
            if (showSettings) settings(body)
            else body.addView(textButton(R.string.settings_first) { showSettings = true; render() }, wrap(top = 12))
        }
        val root = LinearLayout(this).apply {
            orientation = if (expanded) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            setBackgroundColor(color(M.attr.colorSurface))
        }
        val bodyFrame = FrameLayout(this).apply { addView(body, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER_HORIZONTAL)) }
        if (expanded) {
            head.minimumHeight = resources.displayMetrics.heightPixels
            root.addView(scroll(head), LinearLayout.LayoutParams(0, -1, 2f))
            root.addView(scroll(bodyFrame), LinearLayout.LayoutParams(0, -1, 3f))
        } else {
            val stack = column()
            stack.addView(head)
            stack.addView(bodyFrame)
            root.addView(scroll(stack), LinearLayout.LayoutParams(-1, -1))
        }
        val headTop = head.paddingTop
        val bodyTop = bodyFrame.paddingTop
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(safe.left, 0, safe.right, 0)
            head.setPadding(head.paddingLeft, headTop + safe.top, head.paddingRight, head.paddingBottom)
            if (expanded) bodyFrame.setPadding(0, bodyTop + safe.top, 0, safe.bottom)
            else bodyFrame.setPadding(0, 0, 0, safe.bottom)
            insets
        }
        setContentView(root)
        ViewCompat.requestApplyInsets(root)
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

    private fun header(ready: Boolean) = column().apply {
        setBackgroundColor(color(M.attr.colorSurfaceContainer))
        setPadding(dp(20), dp(16), dp(20), dp(24))
        addView(brand())
        if (!ready) {
            addView(text(getString(R.string.setup_title), M.style.TextAppearance_Material3_HeadlineMedium), full(top = 24))
            addView(text(getString(R.string.setup_intro), M.style.TextAppearance_Material3_BodyLarge, muted = true), full(top = 8))
            addView(meter(1 + (if (configured()) 1 else 0) + (if (store.usageMode() != null) 1 else 0), 4), full(top = 20))
            return@apply
        }
        addView(text(getString(R.string.dashboard_ready), M.style.TextAppearance_Material3_HeadlineMedium), full(top = 24))
        val status = LinearLayout(this@MainActivity).apply { gravity = Gravity.TOP }
        statusDot = View(this@MainActivity)
        status.addView(statusDot, LinearLayout.LayoutParams(dp(10), dp(10)).apply { topMargin = dp(6); marginEnd = dp(10) })
        statusText = text("", M.style.TextAppearance_Material3_BodyMedium, muted = true).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        status.addView(statusText, LinearLayout.LayoutParams(0, -2, 1f))
        addView(status, full(top = 10))
        paintStatus()
        addView(filledButton(R.string.open_dashboard, R.drawable.ic_open) {
            store.dismissHome()
            restorePanel()
        }, full(top = 22))
        if (store.usageMode() == UsageMode.DEDICATED && store.suggestHome() && !homeEnabled()) {
            addView(text(getString(R.string.usage_home_optional), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 16))
            addView(tonalButton(R.string.tablet_choose) { enableDedicated() }, wrap(top = 8))
        }
    }

    private fun paintStatus() {
        val view = statusText ?: return
        val usb = LiveUsbPanel.url != null
        val paired = remote() != null
        view.text = when {
            usb -> getString(R.string.status_usb)
            !paired -> getString(R.string.status_address, host())
            link == Link.LIVE -> getString(R.string.status_live, host())
            link == Link.OFFLINE -> getString(R.string.status_offline, host())
            link == Link.REVOKED -> getString(R.string.status_revoked)
            else -> getString(R.string.status_checking, host())
        }
        val tone = when {
            usb || paired && link == Link.LIVE -> getColor(R.color.live)
            paired && link != Link.CHECKING -> color(A.attr.colorError)
            else -> color(M.attr.colorOutline)
        }
        statusDot?.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(tone) }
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
    }

    // Settings, saved as soon as they change

    private fun settings(body: LinearLayout) {
        val prefs = store.read()
        val display = group(body, R.string.display)
        settingsAnchor = display.parent.parent as View
        switchRow(display, R.string.immersive, R.string.immersive_hint, "fullScreen", prefs)
        val awake = listOf("system" to R.string.android_timeout, "charging" to R.string.charging, "always" to R.string.always)
        choiceRow(display, R.string.stay_awake, awake.map { getString(it.second) }, awake.indexOfFirst { it.first == prefs.optString("awake") },
            { listOf(R.string.awake_system_hint, R.string.awake_charging_hint, R.string.awake_always_hint)[it] }) { save("awake", awake[it].first) }
        sliderRow(display, R.string.active_brightness, R.string.active_brightness_hint, "activeBrightness", prefs, 5, 100, 1)

        val standby = group(body, R.string.standby_title)
        val minutes = intArrayOf(0, 1, 3, 5, 15, 30, 60)
        choiceRow(standby, R.string.dim_after, minutes.map { if (it == 0) getString(R.string.never) else resources.getQuantityString(R.plurals.minutes, it, it) },
            minutes.indexOf(prefs.optInt("idleMinutes")), { R.string.dim_after_hint }) { save("idleMinutes", minutes[it]) }
        sliderRow(standby, R.string.idle_brightness, R.string.idle_brightness_hint, "idleBrightness", prefs, 1, 20, 1)
        val styles = listOf("black", "clock")
        choiceRow(standby, R.string.standby_display, listOf(getString(R.string.oled_black), getString(R.string.moving_clock)),
            styles.indexOf(prefs.optString("idleStyle")), { if (it == 1) R.string.idle_clock_hint else R.string.idle_black_hint }) { save("idleStyle", styles[it]) }
        switchRow(standby, R.string.dim_when_offline, R.string.dim_offline_hint, "dimOffline", prefs)
        switchRow(standby, R.string.sleep_offline, R.string.sleep_offline_hint, "sleepOffline", prefs)
        switchRow(standby, R.string.sleep_idle, R.string.sleep_idle_hint, "sleepIdle", prefs)
        switchRow(standby, R.string.oled_protection, R.string.oled_hint, "oled", prefs)

        val battery = group(body, R.string.battery_title)
        lateinit var floor: View
        switchRow(battery, R.string.battery_protection, R.string.battery_hint, "batteryProtection", prefs) { floor.visibility = if (it) View.VISIBLE else View.GONE }
        floor = sliderRow(battery, R.string.battery_floor, R.string.battery_floor_hint, "batteryFloor", prefs, 5, 95, 5)
        floor.visibility = if (prefs.optBoolean("batteryProtection")) View.VISIBLE else View.GONE
        switchRow(battery, R.string.thermal_protection, R.string.thermal_protection_hint, "thermalProtection", prefs)
        val batteryHealth = BatteryHealth.get(this)
        val reading = batteryHealth.read()
        val summary = column().apply { setPadding(dp(16), dp(12), dp(16), dp(12)) }
        val temp = reading.temperatureDeciC?.let { getString(R.string.battery_temp_value, it / 10.0) } ?: getString(R.string.battery_data_unavailable)
        val state = when (reading.status) {
            android.os.BatteryManager.BATTERY_STATUS_CHARGING -> R.string.battery_state_charging
            android.os.BatteryManager.BATTERY_STATUS_FULL -> R.string.battery_state_full
            android.os.BatteryManager.BATTERY_STATUS_NOT_CHARGING -> R.string.battery_state_not_charging
            android.os.BatteryManager.BATTERY_STATUS_DISCHARGING -> R.string.battery_state_discharging
            else -> R.string.battery_data_unavailable
        }
        summary.addView(text(temp + " · " + getString(state), M.style.TextAppearance_Material3_BodyMedium))
        if (reading.plugged == true && (reading.level ?: 0) >= 95) {
            summary.addView(text(getString(R.string.battery_high_charge_notice), M.style.TextAppearance_Material3_BodySmall, muted = true), full(top = 8))
        }
        val guide = when (chargeGuide(Build.MANUFACTURER)) {
            "samsung" -> R.string.charge_guide_samsung
            "google" -> R.string.charge_guide_google
            "lenovo" -> R.string.charge_guide_lenovo
            "asus" -> R.string.charge_guide_asus
            "sony" -> R.string.charge_guide_sony
            else -> R.string.charge_guide_generic
        }
        summary.addView(text(getString(guide), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 8))
        summary.addView(text(getString(R.string.charge_limit_disclaimer), M.style.TextAppearance_Material3_BodySmall, muted = true), full(top = 8))
        battery.addView(summary, full())
        actionRow(battery, R.string.open_battery_settings, null) {
            if (!runCatching { startActivity(Intent("android.intent.action.POWER_USAGE_SUMMARY")) }.isSuccess)
                runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) }
        }
        actionRow(battery, R.string.external_charge_options, R.string.external_charge_options_hint) { configureChargePlug() }
        actionRow(battery, R.string.advanced_charge_options, R.string.advanced_charge_options_hint) {
            runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/d4rken-org/amply"))) }
        }

        if (ready()) {
            val usage = group(body, R.string.usage_device_title)
            val choices = column().apply { setPadding(dp(16), dp(4), dp(16), dp(16)) }
            modeChoices(choices, store.usageMode())
            usage.addView(choices, full())
            switchRow(usage, R.string.auto_open, R.string.auto_open_hint, "autoOpen", prefs)
            switchRow(usage, R.string.pin_dashboard, R.string.pin_hint, "pinScreen", prefs)
            if (homeEnabled()) actionRow(usage, R.string.tablet_disable, R.string.tablet_disable_hint) { disableDedicated() }
            else actionRow(usage, R.string.tablet_choose, R.string.tablet_hint) { enableDedicated() }
        }

        val app = group(body, R.string.app_section)
        val languages = listOf("") + LANGUAGES
        choiceRow(app, R.string.language, languages.map { if (it.isEmpty()) getString(R.string.language_device) else languageName(it) },
            languages.indexOf(appLanguage()).coerceAtLeast(0), { R.string.language_hint }) { setAppLanguage(languages[it]) }
        permissionRow(app, R.string.permission_camera, R.string.permission_camera_hint, cameraAllowed()) { askCamera(false) }
        permissionRow(app, R.string.permission_dnd, R.string.permission_dnd_hint, device.dndAllowed()) { device.askDndAccess() }
        val update = row(app)
        val details = column()
        updateStatus = text("", M.style.TextAppearance_Material3_BodySmall, muted = true).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        details.addView(text(getString(R.string.update_version, BuildConfig.VERSION_NAME), M.style.TextAppearance_Material3_BodyMedium))
        details.addView(updateStatus)
        updateButton = textButton(R.string.update_check) { updateAction() }
        details.addView(updateButton, wrap().apply { marginStart = -dp(12) })
        update.addView(details, full())
        paintUpdate()

        if (configured()) {
            val connection = group(body, R.string.connection)
            actionRow(connection, R.string.scan_again, R.string.scan_again_hint) { openScanner() }
            actionRow(connection, R.string.enter_address, null) { askAddress() }
            actionRow(connection, R.string.usb_question, null) { usbHelp() }
            if (store.session() != null) actionRow(connection, R.string.forget_pairing, R.string.forget_help) { forget() }
        }
        suggestionSettings(body)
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
        updateStatus?.text = message
        updateStatus?.visibility = if (message.isEmpty()) View.GONE else View.VISIBLE
        updateButton?.isEnabled = !updates.checking && !updates.downloading
        updateButton?.setText(if (available == null) R.string.update_check else R.string.update_install)
    }

    private fun updateAction() {
        installFailed = false
        val release = updates.result?.getOrNull()
        if (release == null) {
            updates.check(manual = true) { if (resumed) paintUpdate() }
        } else if (packageManager.canRequestPackageInstalls()) {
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
                val status = runCatching { SuggestionClient.send(applicationContext, message) }.getOrDefault(0)
                runOnUiThread {
                    if (isDestroyed) return@runOnUiThread
                    suggestionSending = false
                    if (status == 200) suggestionDraft = ""
                    render()
                    snack(when (status) {
                        200 -> R.string.suggestion_sent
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
        section.addView(content, full())
    }

    private fun group(body: LinearLayout, @StringRes title: Int): LinearLayout {
        val section = column()
        section.addView(text(getString(title), M.style.TextAppearance_Material3_LabelLarge).apply {
            setTextColor(color(A.attr.colorPrimary))
            setPadding(dp(4), 0, dp(4), 0)
            ViewCompat.setAccessibilityHeading(this, true)
        }, full(bottom = 8))
        val card = MaterialCardView(this).apply {
            radius = dp(20).toFloat()
            cardElevation = 0f
            strokeWidth = 0
            setCardBackgroundColor(color(M.attr.colorSurfaceContainer))
        }
        val rows = column()
        card.addView(rows)
        section.addView(card)
        body.addView(section, full(top = 28))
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
                          changed: ((Boolean) -> Unit)? = null) {
        val row = row(rows)
        row.addView(labels(title, getString(hint)).first, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(16) })
        val toggle = MaterialSwitch(this).apply {
            isChecked = prefs.optBoolean(key)
            isClickable = false
            isFocusable = false
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        row.addView(toggle)
        row.background = ripple()
        row.setOnClickListener {
            toggle.toggle()
            save(key, toggle.isChecked)
            if (key == "pinScreen" && !toggle.isChecked) unpin()
            changed?.invoke(toggle.isChecked)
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

    private fun cameraAllowed() = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    private fun askCamera(thenDnd: Boolean) {
        val appPrefs = getSharedPreferences(APP_PREFS, MODE_PRIVATE)
        // Once refused for good, Android no longer shows its prompt: only the app's own settings page can grant it.
        if (appPrefs.getBoolean("cameraAsked", false) && !shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)) {
            runCatching { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))) }
            return
        }
        appPrefs.edit().putBoolean("cameraAsked", true).apply()
        dndNext = thenDnd
        camera.launch(Manifest.permission.CAMERA)
    }

    private fun askPermissionsOnce() {
        val appPrefs = getSharedPreferences(APP_PREFS, MODE_PRIVATE)
        if (appPrefs.getBoolean("permissionsAsked", false) || (cameraAllowed() && device.dndAllowed())) return
        appPrefs.edit().putBoolean("permissionsAsked", true).apply()
        MaterialAlertDialogBuilder(this).setTitle(R.string.permissions_title).setMessage(R.string.permissions_intro)
            .setNegativeButton(R.string.not_now, null)
            .setPositiveButton(R.string.permission_allow) { _, _ ->
                if (!cameraAllowed()) askCamera(true) else device.askDndAccess()
            }.show()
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
        val manager = getSystemService(ActivityManager::class.java)
        if (manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_PINNED) runCatching { stopLockTask() }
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
            .setMessage(getString(R.string.pair_host, Uri.parse(link.origin).authority ?: link.origin))
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.pair_now) { _, _ -> pair(link) }
            .show()
    }

    private fun pair(target: PairingLink) {
        if (pairing) return
        pairing = true
        pairingError = 0
        render()
        worker.execute {
            val result = runCatching { CompanionClient.pair(target) }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                pairing = false
                val session = result.getOrNull()
                if (session != null && store.pair(session)) {
                    Log.i(COMPANION_LOG, "Wi-Fi pairing completed")
                    LiveUsbPanel.clear()
                    link = Link.CHECKING
                    render()
                    startLive()
                    snack(getString(R.string.paired_with, host()))
                } else {
                    val refused = (result.exceptionOrNull() as? CompanionHttpError)?.status in setOf(400, 401, 403, 404, 410)
                    Log.i(COMPANION_LOG, if (refused) "Wi-Fi pairing expired or refused" else "Wi-Fi pairing unavailable")
                    pairingError = if (refused) R.string.pair_code_error else R.string.pair_network_error
                    render()
                }
            }
        }
    }

    private fun homeEnabled(): Boolean {
        if (Build.VERSION.SDK_INT >= 29) return getSystemService(RoleManager::class.java)?.isRoleHeld(RoleManager.ROLE_HOME) == true
        return packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),
            PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName == packageName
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
            startActivity(Intent(this, PanelActivity::class.java).putExtra(RESTORE_USB, true))
            return true
        }
        val address = store.read().optString("address")
        if (address.isEmpty()) return false
        openPanel(address)
        return true
    }

    private fun openPanel(address: String, ticket: String? = null) {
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
