package com.dashhub.companion

import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.PorterDuff
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.drawable.ColorDrawable
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Switch
import android.widget.TextView
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private val store by lazy { PanelPreferences(this) }
    private var usbPrompt: AlertDialog? = null
    private var advanced = false
    private var pairing = false
    private var modePicker = false
    private var firstRunPicker = false
    private var selectedMode = UsageMode.OCCASIONAL
    private var settingsDraft: JSONObject? = null
    private var captureDraft: (() -> JSONObject)? = null
    private var pairingError = 0
    private val worker = Executors.newSingleThreadExecutor()
    private val ink = Color.rgb(241, 231, 228)
    private val secondary = Color.rgb(191, 179, 185)
    private val accent = Color.rgb(229, 113, 117)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        advanced = savedInstanceState?.getBoolean("advanced") == true || intent.action == SETTINGS_ACTION
        firstRunPicker = savedInstanceState?.getBoolean("firstRunPicker") ?: (!advanced && !store.hasSettings())
        modePicker = savedInstanceState?.getBoolean("modePicker") ?: firstRunPicker
        selectedMode = UsageMode.fromKey(savedInstanceState?.getString("mode") ?: store.usageMode()?.key) ?: UsageMode.OCCASIONAL
        settingsDraft = savedInstanceState?.getString("settingsDraft")?.let { runCatching { JSONObject(it) }.getOrNull() }
        render()
        if (savedInstanceState != null || routeUsb(intent) || modePicker) return
        if (!advanced && (intent.hasCategory(Intent.CATEGORY_HOME) || store.read().optBoolean("autoOpen"))) {
            restorePanel()
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("advanced", advanced)
        outState.putBoolean("modePicker", modePicker)
        outState.putBoolean("firstRunPicker", firstRunPicker)
        outState.putString("mode", selectedMode.key)
        outState.putString("settingsDraft", (captureDraft?.invoke() ?: settingsDraft)?.toString())
        super.onSaveInstanceState(outState)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (routeUsb(intent)) return
        if (intent.action == SETTINGS_ACTION) {
            advanced = true
            modePicker = false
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
        captureDraft = null
        when {
            modePicker -> buildModePicker()
            advanced -> buildSettings()
            else -> buildConnection()
        }
    }

    private fun showModePicker() {
        settingsDraft = captureDraft?.invoke() ?: settingsDraft
        selectedMode = store.usageMode() ?: UsageMode.OCCASIONAL
        modePicker = true
        firstRunPicker = false
        render()
    }

    private fun saveMode(mode: UsageMode) {
        if (!store.applyMode(mode)) return
        settingsDraft?.let {
            it.put("awake", mode.awake).put("idleMinutes", mode.idleMinutes).put("autoOpen", mode.autoOpen)
                .put("oled", mode.oled).put("dimOffline", mode == UsageMode.DEDICATED).put("idleStyle", "black")
        }
        modePicker = false
        firstRunPicker = false
        render()
    }

    private fun buildModePicker() {
        val form = screen(maxWidthDp = 900)
        form.addView(brand(), margins(bottom = 22))
        form.addView(label(R.string.usage_title, 25f, true), margins(bottom = 7))
        form.addView(label(R.string.usage_intro, 15f, muted = true), margins(bottom = 18))
        val choices = columns(form)
        listOf(UsageMode.OCCASIONAL, UsageMode.DEDICATED).forEachIndexed { index, mode ->
            val selected = selectedMode == mode
            val root = if (index == 0) choices.first else choices.second
            val item = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                isClickable = true
                isFocusable = true
                isSelected = selected
                background = raised(if (selected) 0xff421c26.toInt() else 0xff19161d.toInt(), 14,
                    if (selected) accent else 0xff39313e.toInt())
                setPadding(dp(16), dp(14), dp(16), dp(15))
                setOnClickListener { selectedMode = mode; render() }
            }
            val title = if (mode == UsageMode.OCCASIONAL) R.string.usage_occasional else R.string.usage_dedicated
            val detail = if (mode == UsageMode.OCCASIONAL) R.string.usage_occasional_text else R.string.usage_dedicated_text
            val row = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
            row.addView(label(title, 17f, true), LinearLayout.LayoutParams(0, -2, 1f))
            val marker = ImageView(this).apply {
                setImageResource(if (selected) R.drawable.ic_panel_checked else R.drawable.ic_panel_unchecked)
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }
            row.addView(marker, LinearLayout.LayoutParams(-2, -2))
            item.addView(row)
            item.addView(label(detail, 14f, muted = true), margins(top = 5))
            root.addView(item, margins(bottom = 12))
        }
        val footer = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END; setBaselineAligned(false) }
        footer.addView(textAction(if (firstRunPicker) R.string.skip_usage else android.R.string.cancel) {
            if (firstRunPicker) saveMode(UsageMode.OCCASIONAL)
            else { modePicker = false; render() }
        })
        footer.addView(compactAction(if (firstRunPicker) R.string.continue_setup else R.string.use_mode, true) {
            saveMode(selectedMode)
        })
        form.addView(footer, margins(top = 5))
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
            form.addView(action(R.string.open_dashboard, true) {
                store.dismissHome()
                restorePanel()
            }, margins(bottom = 8))
            if (store.suggestHome() && !homeEnabled()) {
                val optional = card(form, R.string.tablet_title)
                optional.addView(label(R.string.usage_home_optional, 14f, muted = true))
                optional.addView(compactAction(R.string.tablet_choose, false) { enableDedicated() }, endMargins(top = 8))
            }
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
                    if (!store.suggestHome() || homeEnabled()) openPanel(address)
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
                    if (!store.suggestHome() || homeEnabled()) openPanel(session.origin)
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
            HOME_REQUEST -> if (!homeEnabled()) disableDedicated(false) else {
                store.dismissHome()
                render()
            }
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

    private fun screen(maxWidthDp: Int = 520): LinearLayout {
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
            minOf(resources.displayMetrics.widthPixels, dp(maxWidthDp)), ViewGroup.LayoutParams.WRAP_CONTENT
        ))
        outer.addOnLayoutChangeListener { _, left, _, right, _, oldLeft, _, oldRight, _ ->
            val width = minOf(right - left, dp(maxWidthDp))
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
        background = raised(if (primary) 0xff6b1a22.toInt() else 0xff25212a.toInt(), 10,
            if (primary) null else 0xff39313e.toInt())
        setOnClickListener { click() }
    }

    private fun compactAction(title: Int, primary: Boolean, click: () -> Unit) =
        action(title, primary, click).apply {
            minHeight = dp(46)
            minimumWidth = 0
            setPadding(dp(14), dp(8), dp(14), dp(8))
        }

    private fun textAction(title: Int, click: () -> Unit) = compactAction(title, false, click).apply {
        setTextColor(secondary)
        background = raised(Color.TRANSPARENT, 10)
    }

    private fun columns(form: LinearLayout): Pair<LinearLayout, LinearLayout> {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBaselineAligned(false)
        }
        val left = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val right = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        row.addView(left, LinearLayout.LayoutParams(-1, -2))
        row.addView(right, LinearLayout.LayoutParams(-1, -2))
        form.addView(row, margins())
        var expanded = false
        row.addOnLayoutChangeListener { _, l, _, r, _, _, _, _, _ ->
            val next = isExpandedPanel(((r - l) / resources.displayMetrics.density).toInt(), resources.configuration.fontScale)
            if (expanded == next) return@addOnLayoutChangeListener
            expanded = next
            row.post {
                row.orientation = if (expanded) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
                left.layoutParams = if (expanded) LinearLayout.LayoutParams(0, -2, 1f) else LinearLayout.LayoutParams(-1, -2)
                right.layoutParams = if (expanded) LinearLayout.LayoutParams(0, -2, 1f).apply {
                    marginStart = dp(14)
                } else LinearLayout.LayoutParams(-1, -2)
            }
        }
        return left to right
    }

    private fun buildSettings() {
        val prefs = settingsDraft ?: store.read()
        val form = screen(maxWidthDp = 1020)
        val top = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        val back = ImageButton(this).apply {
            setImageResource(R.drawable.ic_panel_back)
            contentDescription = getString(R.string.back_to_connection)
            minimumWidth = 0
            setPadding(0, 0, 0, 0)
            background = raised(0xff25212a.toInt(), 10, 0xff39313e.toInt())
            setOnClickListener {
                settingsDraft = captureDraft?.invoke()
                advanced = false
                render()
            }
        }
        top.addView(back, LinearLayout.LayoutParams(dp(46), dp(46)).apply { marginEnd = dp(12) })
        top.addView(label(R.string.device_settings, 24f, true), LinearLayout.LayoutParams(0, -2, 1f))
        form.addView(top, margins(bottom = 18))
        val sections = columns(form)
        val display = card(sections.first, R.string.display)
        val full = toggle(display, R.string.immersive, prefs.optBoolean("fullScreen"))
        val awakeOptions = arrayOf("charging", "always", "system")
        val awake = picker(display, R.string.stay_awake, intArrayOf(R.string.charging, R.string.always, R.string.android_timeout), awakeOptions.indexOf(prefs.optString("awake")))
        val active = slider(display, R.string.active_brightness, 5, 100, prefs.optInt("activeBrightness"))
        val standbyCard = card(sections.second, R.string.standby_title)
        val idleOptions = intArrayOf(0, 1, 3, 5, 15, 30, 60)
        val idleLabels = idleOptions.map { if (it == 0) getString(R.string.never) else resources.getQuantityString(R.plurals.minutes, it, it) }
        val idle = picker(standbyCard, R.string.dim_after, idleLabels, idleOptions.indexOf(prefs.optInt("idleMinutes")))
        val standby = slider(standbyCard, R.string.idle_brightness, 1, 20, prefs.optInt("idleBrightness"))
        val style = picker(standbyCard, R.string.standby_display, intArrayOf(R.string.oled_black, R.string.moving_clock), if (prefs.optString("idleStyle") == "clock") 1 else 0)
        val offline = toggle(standbyCard, R.string.dim_when_offline, prefs.optBoolean("dimOffline"))
        val oled = toggle(standbyCard, R.string.oled_protection, prefs.optBoolean("oled"))
        standbyCard.addView(label(R.string.oled_hint, 13f, muted = true))
        val protection = toggle(standbyCard, R.string.battery_protection, prefs.optBoolean("batteryProtection"))
        standbyCard.addView(label(R.string.battery_hint, 13f, muted = true))
        val tablet = card(sections.first, R.string.usage_device_title)
        tablet.addView(label(when (store.usageMode()) {
            UsageMode.OCCASIONAL -> R.string.usage_occasional
            UsageMode.DEDICATED -> R.string.usage_dedicated
            null -> R.string.usage_custom
        }, 15f, bold = true))
        tablet.addView(compactAction(R.string.change_usage, false) { showModePicker() }, endMargins(top = 8, bottom = 8))
        val pinned = toggle(tablet, R.string.pin_dashboard, prefs.optBoolean("pinScreen"))
        tablet.addView(label(R.string.pin_hint, 13f, muted = true))
        val autoOpen = toggle(tablet, R.string.auto_open, prefs.optBoolean("autoOpen"))
        if (homeEnabled()) {
            tablet.addView(textAction(R.string.tablet_disable) {
                settingsDraft = captureDraft?.invoke()
                disableDedicated()
            }, endMargins(top = 6))
        } else {
            tablet.addView(textAction(R.string.tablet_choose) {
                settingsDraft = captureDraft?.invoke()
                enableDedicated()
            }, endMargins(top = 6))
        }

        captureDraft = {
            JSONObject(prefs.toString()).apply {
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
        }
        val notice = label(R.string.settings_saved, 14f, muted = true).apply {
            visibility = View.GONE
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            gravity = Gravity.END
        }
        form.addView(notice, margins(bottom = 5))
        form.addView(compactAction(R.string.save_settings, true) {
            val next = captureDraft?.invoke() ?: return@compactAction
            val saved = store.save(next)
            if (saved) settingsDraft = null
            notice.visibility = View.VISIBLE
            notice.text = getString(if (saved) R.string.settings_saved else R.string.settings_error)
        }, endMargins(bottom = 10))
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (modePicker) {
            if (firstRunPicker) saveMode(UsageMode.OCCASIONAL)
            else { modePicker = false; render() }
        } else if (advanced) {
            settingsDraft = captureDraft?.invoke()
            advanced = false
            render()
        } else super.onBackPressed()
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
        minHeight = dp(50)
        setPadding(dp(7), dp(6), dp(7), dp(6))
        setShowText(false)
        switchMinWidth = dp(44)
        switchPadding = dp(12)
        splitTrack = false
        thumbDrawable = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setSize(dp(18), dp(18))
            setColor(Color.WHITE)
        }
        trackDrawable = GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            setSize(dp(44), dp(24))
            cornerRadius = dp(12).toFloat()
            setColor(Color.WHITE)
        }
        val checkedState = arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf())
        thumbTintMode = PorterDuff.Mode.SRC_IN
        trackTintMode = PorterDuff.Mode.SRC_IN
        thumbTintList = ColorStateList(checkedState, intArrayOf(0xffffece7.toInt(), 0xffcbbec2.toInt()))
        trackTintList = ColorStateList(checkedState, intArrayOf(0xffa4424e.toInt(), 0xff574c5b.toInt()))
        background = raised(Color.TRANSPARENT, 10)
        isChecked = checked
        card.addView(this, margins())
    }

    private fun picker(card: LinearLayout, title: Int, labels: IntArray, selected: Int): Choice =
        picker(card, title, labels.map { getString(it) }, selected)

    private fun picker(card: LinearLayout, title: Int, labels: List<String>, selected: Int) =
        Choice(card, title, labels, selected)

    private inner class Choice(card: LinearLayout, private val title: Int, private val options: List<String>, selected: Int) {
        var selectedItemPosition: Int = selected.coerceIn(options.indices)
            private set
        private val field = Button(this@MainActivity).apply {
            id = View.generateViewId()
            isAllCaps = false
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
            setPaddingRelative(dp(12), dp(8), dp(12), dp(8))
            minHeight = dp(48)
            setTextColor(ink)
            textSize = 15f
            setCompoundDrawablesRelativeWithIntrinsicBounds(0, 0, R.drawable.ic_panel_expand, 0)
            compoundDrawablePadding = dp(8)
            background = raised(0xff25212a.toInt(), 10, 0xff514553.toInt())
            setOnClickListener { showOptions() }
        }

        init {
            card.addView(label(title, bold = true).apply { labelFor = field.id }, margins(top = 8, bottom = 5))
            card.addView(field, margins(bottom = 5))
            updateField()
        }

        private fun updateField() {
            field.text = options[selectedItemPosition]
            field.contentDescription = getString(R.string.option_value, getString(title), options[selectedItemPosition])
        }

        private fun showOptions() {
            val dialog = Dialog(this@MainActivity)
            val sheet = LinearLayout(this@MainActivity).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(16), dp(14), dp(16), dp(10))
                background = shape(0xff242029.toInt(), 16, 0xff514553.toInt())
            }
            sheet.addView(label(title, 18f, bold = true), margins(bottom = 10))
            val items = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL }
            options.forEachIndexed { index, option ->
                val selected = index == selectedItemPosition
                val row = LinearLayout(this@MainActivity).apply {
                    isFocusable = true
                    isClickable = true
                    isSelected = selected
                    minimumHeight = dp(49)
                    gravity = Gravity.CENTER_VERTICAL
                    background = raised(if (selected) 0xff6b1a22.toInt() else 0xff242029.toInt(), 10,
                        if (selected) 0xffce666c.toInt() else null)
                    setPaddingRelative(dp(12), dp(7), dp(12), dp(7))
                    contentDescription = option
                    accessibilityDelegate = object : View.AccessibilityDelegate() {
                        override fun onInitializeAccessibilityNodeInfo(host: View, info: android.view.accessibility.AccessibilityNodeInfo) {
                            super.onInitializeAccessibilityNodeInfo(host, info)
                            info.className = "android.widget.RadioButton"
                            info.isCheckable = true
                            info.isChecked = selected
                        }
                    }
                    setOnClickListener {
                        selectedItemPosition = index
                        updateField()
                        dialog.dismiss()
                    }
                }
                row.addView(TextView(this@MainActivity).apply {
                    text = option
                    textSize = 15f
                    setTextColor(if (selected) 0xfffff1ed.toInt() else ink)
                    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                }, LinearLayout.LayoutParams(0, -2, 1f))
                if (selected) row.addView(ImageView(this@MainActivity).apply {
                    setImageResource(R.drawable.ic_panel_checked)
                    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                }, LinearLayout.LayoutParams(-2, -2))
                items.addView(row, margins(bottom = 4))
            }
            val scroll = object : ScrollView(this@MainActivity) {
                override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                    val limit = (resources.displayMetrics.heightPixels * .54).toInt().coerceAtLeast(dp(96))
                    super.onMeasure(widthMeasureSpec, View.MeasureSpec.makeMeasureSpec(limit, View.MeasureSpec.AT_MOST))
                }
            }.apply { addView(items) }
            sheet.addView(scroll, LinearLayout.LayoutParams(-1, -2))
            sheet.addView(textAction(android.R.string.cancel) { dialog.dismiss() }, endMargins(top = 3))
            dialog.setContentView(sheet)
            dialog.setCanceledOnTouchOutside(true)
            dialog.show()
            dialog.window?.apply {
                setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
                addFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND)
                setDimAmount(.58f)
                setLayout(minOf(dp(420), resources.displayMetrics.widthPixels - dp(34)), -2)
            }
        }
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

    private fun endMargins(top: Int = 0, bottom: Int = 0) = LinearLayout.LayoutParams(-2, -2).apply {
        gravity = Gravity.END
        setMargins(0, dp(top), 0, dp(bottom))
    }

    private fun raised(color: Int, radius: Int, border: Int? = null) =
        RippleDrawable(ColorStateList.valueOf(0x33e57175), shape(color, radius, border), shape(Color.WHITE, radius))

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
