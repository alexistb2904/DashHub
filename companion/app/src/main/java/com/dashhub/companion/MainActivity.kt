package com.dashhub.companion

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.InputType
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

class MainActivity : Activity() {
    private val store by lazy { PanelPreferences(this) }
    private var usbPrompt: AlertDialog? = null
    private val ink = Color.rgb(241, 231, 228)
    private val secondary = Color.rgb(191, 179, 185)
    private val accent = Color.rgb(229, 113, 117)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        buildSettings()
        if (savedInstanceState != null || routeUsb(intent)) return
        val prefs = store.read()
        val address = prefs.optString("address")
        if (prefs.optBoolean("autoOpen") && address.isNotEmpty()) openPanel(address)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        routeUsb(intent)
    }

    private fun routeUsb(incoming: Intent): Boolean {
        val requested = runCatching { incoming.getStringExtra(PANEL_URL) }.getOrNull() ?: return false
        incoming.removeExtra(PANEL_URL)
        val address = usbScreenUrl(requested) ?: return true
        usbPrompt?.dismiss()
        usbPrompt = AlertDialog.Builder(this)
            .setTitle(R.string.usb_title)
            .setMessage(R.string.usb_body)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.open_dashboard) { _, _ ->
                openPanel(address)
            }
            .show()
        return true
    }

    private fun openPanel(address: String) {
        startActivity(Intent(this, PanelActivity::class.java).putExtra(PANEL_URL, address))
    }

    private fun buildSettings() {
        val prefs = store.read()
        val scroll = ScrollView(this).apply {
            isFillViewport = true
            clipToPadding = false
            setBackgroundColor(Color.rgb(16, 14, 19))
        }
        scroll.setOnApplyWindowInsetsListener { view, insets ->
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                val type = android.view.WindowInsets.Type
                    .systemBars() or android.view.WindowInsets.Type.displayCutout() or android.view.WindowInsets.Type.ime()
                val safe = insets.getInsets(type)
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            }
            insets
        }
        val outer = LinearLayout(this).apply { gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL }
        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(18), dp(16), dp(18))
        }
        val formParams = LinearLayout.LayoutParams(
            minOf(resources.displayMetrics.widthPixels, dp(620)), ViewGroup.LayoutParams.WRAP_CONTENT
        )
        outer.addView(form, formParams)
        outer.addOnLayoutChangeListener { _, left, _, right, _, oldLeft, _, oldRight, _ ->
            val width = minOf(right - left, dp(620))
            if (right - left != oldRight - oldLeft && width > 0 && form.layoutParams.width != width)
                form.layoutParams = form.layoutParams.apply { this.width = width }
        }
        val header = LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(ImageView(context).apply { setImageResource(R.mipmap.ic_launcher) }, LinearLayout.LayoutParams(dp(46), dp(46)))
            addView(LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(12), 0, 0, 0)
                addView(label(R.string.app_name, 22f, true))
                addView(label(R.string.setup_subtitle, 14f, muted = true))
            })
        }
        form.addView(header, margins(bottom = 16))
        val connection = card(form, R.string.connection)
        connection.addView(label(R.string.connection_help, 14f, muted = true), margins(bottom = 10))
        val address = EditText(this).apply {
            id = View.generateViewId()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            isSingleLine = true
            hint = "http://192.168.1.20:8765/"
            setText(prefs.optString("address"))
            setTextColor(ink)
            setHintTextColor(secondary)
            textSize = 15f
            minHeight = dp(50)
            setPadding(dp(12), dp(8), dp(12), dp(8))
            background = shape(Color.rgb(37, 33, 42), 10)
        }
        connection.addView(label(R.string.screen_address, bold = true).apply { labelFor = address.id })
        connection.addView(address, margins(bottom = 6))
        val autoOpen = toggle(connection, R.string.auto_open, prefs.optBoolean("autoOpen"))
        connection.addView(label(R.string.usb_help, 13f, muted = true), margins(top = 5))
        val display = card(form, R.string.display)
        val full = toggle(display, R.string.immersive, prefs.optBoolean("fullScreen"))
        val awakeOptions = arrayOf("charging", "always", "never")
        val awake = picker(display, R.string.stay_awake, intArrayOf(R.string.charging, R.string.always, R.string.android_timeout), awakeOptions.indexOf(prefs.optString("awake")))
        val idleOptions = intArrayOf(0, 1, 3, 5, 15, 30, 60)
        val idleLabels = idleOptions.map { if (it == 0) getString(R.string.never) else resources.getQuantityString(R.plurals.minutes, it, it) }
        val idle = picker(display, R.string.dim_after, idleLabels, idleOptions.indexOf(prefs.optInt("idleMinutes")))
        val active = slider(display, R.string.active_brightness, 5, 100, prefs.optInt("activeBrightness"))
        val standby = slider(display, R.string.idle_brightness, 1, 20, prefs.optInt("idleBrightness"))
        val style = picker(display, R.string.standby_display, intArrayOf(R.string.oled_black, R.string.moving_clock), if (prefs.optString("idleStyle") == "clock") 1 else 0)
        val offline = toggle(display, R.string.dim_when_offline, prefs.optBoolean("dimOffline"))
        val pin = toggle(display, R.string.pin_dashboard, prefs.optBoolean("pinScreen"))
        display.addView(label(R.string.pin_hint, 13f, muted = true))
        val notice = label(R.string.settings_saved, 14f, muted = true).apply { visibility = View.GONE }
        form.addView(notice, margins(bottom = 9))
        val save = Button(this).apply {
            text = getString(if (address.text.isNotBlank()) R.string.save_and_open else R.string.save_settings)
            isAllCaps = false
            minHeight = dp(50)
            setTextColor(Color.WHITE)
            background = shape(Color.rgb(107, 26, 34), 10)
            setOnClickListener {
                val input = address.text.toString().trim()
                val entered = if (input.isEmpty() || "://" in input) input else "http://$input"
                if (entered.isNotEmpty() && lanScreenUrl(entered) == null) {
                    address.error = getString(R.string.address_error)
                    address.requestFocus()
                    return@setOnClickListener
                }
                val next = JSONObject().apply {
                    put("address", entered)
                    put("autoOpen", autoOpen.isChecked)
                    put("fullScreen", full.isChecked)
                    put("awake", awakeOptions[awake.selectedItemPosition])
                    put("idleMinutes", idleOptions[idle.selectedItemPosition])
                    put("activeBrightness", active.progress + 5)
                    put("idleBrightness", standby.progress + 1)
                    put("idleStyle", if (style.selectedItemPosition == 1) "clock" else "black")
                    put("dimOffline", offline.isChecked)
                    put("pinScreen", pin.isChecked)
                }
                notice.visibility = View.VISIBLE
                val saved = store.save(next)
                notice.text = getString(if (saved) R.string.settings_saved else R.string.settings_error)
                if (saved && entered.isNotEmpty()) openPanel(entered)
            }
        }
        address.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(text: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(text: CharSequence?, start: Int, before: Int, count: Int) {
                save.setText(if (text.isNullOrBlank()) R.string.save_settings else R.string.save_and_open)
            }
            override fun afterTextChanged(text: android.text.Editable?) = Unit
        })
        form.addView(save)
        scroll.addView(outer)
        setContentView(scroll)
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
        super.onDestroy()
    }
}
