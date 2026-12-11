package com.dashhub.companion

import android.app.Activity
import android.app.AlertDialog
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Spinner
import android.widget.Switch
import android.widget.TextView
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private val store by lazy { PanelPreferences(this) }
    private var usbPrompt: AlertDialog? = null
    private var advanced = false
    private var pairing = false
    private var pairingError = 0
    private val worker = Executors.newSingleThreadExecutor()
    private val ink = Color.rgb(241, 231, 228)
    private val secondary = Color.rgb(191, 179, 185)
    private val accent = Color.rgb(229, 113, 117)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        advanced = savedInstanceState?.getBoolean("advanced") == true || intent.action == SETTINGS_ACTION
        render()
        if (savedInstanceState != null || routeUsb(intent)) return
        if (!advanced && (intent.hasCategory(Intent.CATEGORY_HOME) || store.read().optBoolean("autoOpen"))) {
            restorePanel()
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("advanced", advanced)
        super.onSaveInstanceState(outState)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (routeUsb(intent)) return
        if (intent.action == SETTINGS_ACTION) {
            advanced = true
            render()
        } else if (intent.hasCategory(Intent.CATEGORY_HOME)) {
            if (!restorePanel()) {
                advanced = false
                render()
            }
        }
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

    private fun render() {
        if (advanced) buildSettings() else buildConnection()
    }

    private fun buildConnection() {
        val prefs = store.read()
        val address = prefs.optString("address")
        val usbReady = LiveUsbPanel.url != null
        val configured = address.isNotEmpty() || usbReady
        val session = store.session()
        val form = screen()
        form.addView(brand(), margins(bottom = 24))
        val title = if (!configured) R.string.connect_android else R.string.dashboard_ready
        form.addView(label(title, 26f, true), margins(bottom = 6))
        if (!configured) {
            form.addView(label(R.string.qr_help, 15f, muted = true), margins(bottom = 17))
        } else {
            form.addView(TextView(this).apply {
                text = if (usbReady) getString(R.string.usb_connection) else address
                textSize = 14f
                setTextColor(secondary)
            }, margins(bottom = 17))
            form.addView(action(R.string.open_dashboard, true) { restorePanel() }, margins(bottom = 8))
        }
        if (pairing) form.addView(label(R.string.pairing_progress, muted = true), margins(bottom = 10))
        if (pairingError != 0) form.addView(label(pairingError, muted = true), margins(bottom = 10))
        form.addView(action(R.string.scan_qr, !configured) {
            startActivityForResult(Intent(this, QrScanActivity::class.java), SCAN_REQUEST)
        }.apply { isEnabled = !pairing }, margins(bottom = 8))
        form.addView(action(R.string.enter_address, false) { askAddress() }, margins(bottom = 8))
        form.addView(action(R.string.usb_connection, false) {
            AlertDialog.Builder(this).setTitle(R.string.usb_connection).setMessage(R.string.usb_connection_help)
                .setPositiveButton(android.R.string.ok, null).show()
        }, margins(top = 8))
        form.addView(action(R.string.device_settings, false) { advanced = true; render() }, margins(top = 8))
        if (session != null) {
            form.addView(action(R.string.forget_pairing, false) {
                AlertDialog.Builder(this).setTitle(R.string.forget_pairing).setMessage(R.string.forget_help)
                    .setNegativeButton(android.R.string.cancel, null)
                    .setPositiveButton(R.string.forget_pairing) { _, _ ->
                        store.forget()
                        store.save(store.read().put("address", ""))
                        render()
                    }.show()
            }, margins(top = 8))
        }
    }

    private fun askAddress() {
        val prefs = store.read()
        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            isSingleLine = true
            hint = "http://192.168.1.20:8765/"
            setPadding(dp(20), dp(12), dp(20), dp(12))
            setText(prefs.optString("address"))
        }
        val dialog = AlertDialog.Builder(this)
            .setTitle(R.string.screen_address)
            .setMessage(R.string.connection_help)
            .setView(input)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.open_dashboard, null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val value = input.text.toString().trim()
                val link = pairingLink(value)
                if (link != null) {
                    dialog.dismiss()
                    confirmPairing(link)
                    return@setOnClickListener
                }
                val address = lanScreenUrl(if ("://" in value) value else "http://$value")
                if (address == null) {
                    input.error = getString(R.string.address_error)
                } else if (store.save(prefs.put("address", address))) {
                    if (store.session()?.origin != address) store.forget()
                    LiveUsbPanel.clear()
                    dialog.dismiss()
                    render()
                    openPanel(address)
                }
            }
        }
        dialog.show()
    }

    private fun confirmPairing(link: PairingLink) {
        AlertDialog.Builder(this).setTitle(R.string.pair_title)
            .setMessage(getString(R.string.pair_host, link.origin))
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.pair_now) { _, _ -> pair(link) }
            .show()
    }

    private fun pair(link: PairingLink) {
        if (pairing) return
        pairing = true
        pairingError = 0
        render()
        worker.execute {
            val result = runCatching { CompanionClient.pair(link) }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                pairing = false
                val session = result.getOrNull()
                if (session != null && store.pair(session)) {
                    Log.i(COMPANION_LOG, "Wi-Fi pairing completed")
                    LiveUsbPanel.clear()
                    render()
                    openPanel(session.origin)
                } else {
                    val status = (result.exceptionOrNull() as? CompanionHttpError)?.status
                    Log.i(COMPANION_LOG, if (status in setOf(400, 401, 403, 404, 410)) "Wi-Fi pairing expired or refused" else "Wi-Fi pairing unavailable")
                    pairingError = if (status in setOf(400, 401, 403, 404, 410)) R.string.pair_code_error else R.string.pair_network_error
                    render()
                }
            }
        }
    }

    private fun homeEnabled(): Boolean {
        if (Build.VERSION.SDK_INT >= 29) {
            return getSystemService(RoleManager::class.java)?.isRoleHeld(RoleManager.ROLE_HOME) == true
        }
        return packageManager.resolveActivity(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY
        )?.activityInfo?.packageName == packageName
    }

    private fun homeAlias() = ComponentName(packageName, "$packageName.TabletHome")

    private fun enableDedicated() {
        AlertDialog.Builder(this).setTitle(R.string.tablet_title).setMessage(R.string.tablet_confirm)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.tablet_choose) { _, _ ->
                packageManager.setComponentEnabledSetting(homeAlias(), PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP)
                val chooser = if (Build.VERSION.SDK_INT >= 29) {
                    val roles = getSystemService(RoleManager::class.java)
                    roles?.takeIf { it.isRoleAvailable(RoleManager.ROLE_HOME) }?.createRequestRoleIntent(RoleManager.ROLE_HOME)
                } else null
                runCatching { startActivityForResult(chooser ?: Intent(Settings.ACTION_HOME_SETTINGS), HOME_REQUEST) }
                    .onFailure { disableDedicated(false) }
            }.show()
    }

    private fun disableDedicated(openSettings: Boolean = true) {
        packageManager.setComponentEnabledSetting(homeAlias(), PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP)
        render()
        if (openSettings) runCatching { startActivity(Intent(Settings.ACTION_HOME_SETTINGS)) }
    }

    @Suppress("DEPRECATION")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        when (requestCode) {
            SCAN_REQUEST -> if (resultCode == RESULT_OK) data?.getStringExtra("qr")?.let(::pairingLink)?.let(::confirmPairing)
            HOME_REQUEST -> if (!homeEnabled()) disableDedicated(false) else render()
        }
    }

    private fun routeUsb(incoming: Intent): Boolean {
        val requested = runCatching { incoming.getStringExtra(PANEL_URL) }.getOrNull() ?: return false
        val ticket = runCatching { incoming.getStringExtra(COMPANION_TICKET) }.getOrNull()
            ?.takeIf { it.matches(Regex("[A-Za-z0-9_-]{20,128}")) }
        incoming.removeExtra(PANEL_URL)
        incoming.removeExtra(COMPANION_TICKET)
        val address = usbScreenUrl(requested) ?: return true
        usbPrompt?.dismiss()
        usbPrompt = AlertDialog.Builder(this)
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

    private fun openPanel(address: String, ticket: String? = null) {
        startActivity(Intent(this, PanelActivity::class.java).putExtra(PANEL_URL, address).apply {
            if (ticket != null) putExtra(COMPANION_TICKET, ticket)
        })
    }

    private fun screen(): LinearLayout {
        val scroll = ScrollView(this).apply {
            isFillViewport = true
            clipToPadding = false
            setBackgroundColor(Color.rgb(16, 14, 19))
        }
        scroll.setOnApplyWindowInsetsListener { view, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val type = android.view.WindowInsets.Type.systemBars() or
                    android.view.WindowInsets.Type.displayCutout() or android.view.WindowInsets.Type.ime()
                val safe = insets.getInsets(type)
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            }
            insets
        }
        val outer = LinearLayout(this).apply { gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL }
        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(22), dp(20), dp(22))
        }
        outer.addView(form, LinearLayout.LayoutParams(
            minOf(resources.displayMetrics.widthPixels, dp(520)), ViewGroup.LayoutParams.WRAP_CONTENT
        ))
        outer.addOnLayoutChangeListener { _, left, _, right, _, oldLeft, _, oldRight, _ ->
            val width = minOf(right - left, dp(520))
            if (right - left != oldRight - oldLeft && width > 0 && form.layoutParams.width != width)
                form.layoutParams = form.layoutParams.apply { this.width = width }
        }
        scroll.addView(outer)
        setContentView(scroll)
        return form
    }

    private fun brand() = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        val mark = ImageView(context).apply { setImageResource(R.mipmap.ic_launcher) }
        addView(mark, LinearLayout.LayoutParams(dp(38), dp(38)))
        addView(label(R.string.app_name, 18f, true).apply { setPadding(dp(9), 0, 0, 0) })
    }

    private fun action(title: Int, primary: Boolean, click: () -> Unit) = Button(this).apply {
        setText(title)
        isAllCaps = false
        minHeight = dp(50)
        setTextColor(ink)
        background = shape(if (primary) Color.rgb(107, 26, 34) else Color.rgb(37, 33, 42), 10,
            if (primary) null else Color.rgb(57, 49, 62))
        setOnClickListener { click() }
    }

    private fun buildSettings() {
        val prefs = store.read()
        val form = screen()
        form.addView(action(R.string.back_to_connection, false) { advanced = false; render() }, margins(bottom = 16))
        form.addView(label(R.string.device_settings, 24f, true), margins(bottom = 14))
        val display = card(form, R.string.display)
        val full = toggle(display, R.string.immersive, prefs.optBoolean("fullScreen"))
        val awakeOptions = arrayOf("charging", "always", "system")
        val awake = picker(display, R.string.stay_awake, intArrayOf(R.string.charging, R.string.always, R.string.android_timeout), awakeOptions.indexOf(prefs.optString("awake")))
        val idleOptions = intArrayOf(0, 1, 3, 5, 15, 30, 60)
        val idleLabels = idleOptions.map { if (it == 0) getString(R.string.never) else resources.getQuantityString(R.plurals.minutes, it, it) }
        val idle = picker(display, R.string.dim_after, idleLabels, idleOptions.indexOf(prefs.optInt("idleMinutes")))
        val active = slider(display, R.string.active_brightness, 5, 100, prefs.optInt("activeBrightness"))
        val standby = slider(display, R.string.idle_brightness, 1, 20, prefs.optInt("idleBrightness"))
        val style = picker(display, R.string.standby_display, intArrayOf(R.string.oled_black, R.string.moving_clock), if (prefs.optString("idleStyle") == "clock") 1 else 0)
        val offline = toggle(display, R.string.dim_when_offline, prefs.optBoolean("dimOffline"))
        val oled = toggle(display, R.string.oled_protection, prefs.optBoolean("oled"))
        display.addView(label(R.string.oled_hint, 13f, muted = true))
        val protection = toggle(display, R.string.battery_protection, prefs.optBoolean("batteryProtection"))
        display.addView(label(R.string.battery_hint, 13f, muted = true))
        val tablet = card(form, R.string.tablet_title)
        tablet.addView(label(R.string.tablet_hint, 14f, muted = true))
        val pinned = toggle(tablet, R.string.pin_dashboard, prefs.optBoolean("pinScreen"))
        tablet.addView(label(R.string.pin_hint, 13f, muted = true))
        val autoOpen = toggle(tablet, R.string.auto_open, prefs.optBoolean("autoOpen"))
        val notice = label(R.string.settings_saved, 14f, muted = true).apply { visibility = View.GONE }
        form.addView(notice, margins(bottom = 9))
        val save = action(R.string.save_settings, true) {
            val next = prefs.apply {
                put("autoOpen", autoOpen.isChecked)
                put("fullScreen", full.isChecked)
                put("awake", awakeOptions[awake.selectedItemPosition])
                put("idleMinutes", idleOptions[idle.selectedItemPosition])
                put("activeBrightness", active.progress + 5)
                put("idleBrightness", standby.progress + 1)
                put("idleStyle", if (style.selectedItemPosition == 1) "clock" else "black")
                put("dimOffline", offline.isChecked)
                put("pinScreen", pinned.isChecked)
                put("oled", oled.isChecked)
                put("batteryProtection", protection.isChecked)
            }
            notice.visibility = View.VISIBLE
            notice.text = getString(if (store.save(next)) R.string.settings_saved else R.string.settings_error)
        }
        form.addView(save, margins(bottom = 10))
        if (homeEnabled()) form.addView(action(R.string.tablet_disable, false) { disableDedicated() })
        else form.addView(action(R.string.tablet_choose, false) { enableDedicated() })
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (advanced) { advanced = false; render() } else super.onBackPressed()
    }

    private fun card(form: LinearLayout, title: Int) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        background = shape(Color.rgb(25, 22, 29), 14, Color.rgb(57, 49, 62))
        setPadding(dp(16), dp(12), dp(16), dp(14))
        addView(label(title, 18f, bold = true), margins(bottom = 7))
        form.addView(this, margins(bottom = 12))
    }

    private fun toggle(card: LinearLayout, title: Int, checked: Boolean) = Switch(this).apply {
        setText(title)
        setTextColor(ink)
        textSize = 15f
        minHeight = dp(48)
        isChecked = checked
        card.addView(this, margins())
    }

    private fun picker(card: LinearLayout, title: Int, labels: IntArray, selected: Int): Spinner =
        picker(card, title, labels.map { getString(it) }, selected)

    private fun picker(card: LinearLayout, title: Int, labels: List<String>, selected: Int) =
        Spinner(this, Spinner.MODE_DROPDOWN).apply {
            id = View.generateViewId()
            minimumHeight = dp(48)
            setPadding(dp(8), 0, dp(4), 0)
            backgroundTintList = ColorStateList.valueOf(secondary)
            adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_item, labels).also {
                it.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
            }
            setSelection(selected.coerceIn(labels.indices))
            val pickerId = id
            card.addView(label(title, bold = true).apply { labelFor = pickerId }, margins(top = 5))
            card.addView(this, margins(bottom = 2))
        }

    private fun slider(card: LinearLayout, title: Int, min: Int, max: Int, value: Int): SeekBar {
        val caption = label(title, bold = true)
        card.addView(caption, margins(top = 7))
        fun describe(progress: Int) { caption.text = getString(R.string.percentage_label, getString(title), progress + min) }
        val seek = SeekBar(this).apply {
            id = View.generateViewId()
            this.max = max - min
            progress = (value - min).coerceIn(0, this.max)
            minHeight = dp(44)
            progressTintList = ColorStateList.valueOf(accent)
            thumbTintList = ColorStateList.valueOf(accent)
            contentDescription = getString(title)
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(view: SeekBar, progress: Int, fromUser: Boolean) = describe(progress)
                override fun onStartTrackingTouch(view: SeekBar) = Unit
                override fun onStopTrackingTouch(view: SeekBar) = Unit
            })
            describe(progress)
        }
        caption.labelFor = seek.id
        card.addView(seek)
        return seek
    }

    private fun label(text: Int, size: Float = 15f, bold: Boolean = false, muted: Boolean = false) =
        TextView(this).apply {
            setText(text)
            textSize = size
            setTextColor(if (muted) secondary else ink)
            if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        }

    private fun margins(top: Int = 0, bottom: Int = 0) = LinearLayout.LayoutParams(-1, -2).apply {
        setMargins(0, dp(top), 0, dp(bottom))
    }

    private fun shape(color: Int, radius: Int, border: Int? = null) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radius).toFloat()
        if (border != null) setStroke(dp(1), border)
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()

    override fun onDestroy() {
        usbPrompt?.dismiss()
        worker.shutdownNow()
        super.onDestroy()
    }
}

internal const val SETTINGS_ACTION = "com.dashhub.companion.SETTINGS"
private const val SCAN_REQUEST = 41
private const val HOME_REQUEST = 42
