package com.dashhub.companion

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.drawable.StateListDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.BaseInputConnection
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputMethodManager
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageButton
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
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.PopupMenu
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.widget.TextViewCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.color.MaterialColors
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import kotlin.math.hypot
import com.google.android.material.R as M
import androidx.appcompat.R as A

/** This device as the keyboard and mouse of another one. Needs no DashHub on either side. */
class InputActivity : AppCompatActivity() {
    private val prefs by lazy { InputPreferences(this) }
    private val changed: () -> Unit = { runOnUiThread { if (!isDestroyed) render() } }
    private val mods = linkedSetOf<String>()
    private val modKeys = mutableMapOf<String, View>()
    private var drawn: Any? = null
    private var pad: Pad? = null
    private var refused = false

    private val permission = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { granted ->
        // Once refused for good, Android no longer shows its question: only the app's own settings page is left.
        refused = granted.any { !it.value && !ActivityCompat.shouldShowRequestPermissionRationale(this, it.key) }
        InputService.start(this)
        render()
    }
    private val system = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { InputService.start(this) }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        render()
    }

    override fun onStart() {
        super.onStart()
        BluetoothKeyboard.watchers += changed
        if (BluetoothKeyboard.missing(this).isEmpty()) InputService.start(this)
        render()
    }

    override fun onPause() {
        BluetoothKeyboard.release()
        super.onPause()
    }

    override fun onStop() {
        BluetoothKeyboard.watchers -= changed
        // Turned round or asking Android something, it is still in use.
        if (isFinishing && !prefs.stay) InputService.stop(this)
        super.onStop()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        drawn = null
        render()
    }

    private fun render() {
        val status = BluetoothKeyboard.status
        val why = BluetoothKeyboard.missing(this).ifEmpty { status.why }
        val next = listOf(why, status, refused)
        if (next == drawn) return
        drawn = next
        val config = resources.configuration
        val wide = config.screenWidthDp > config.screenHeightDp && config.screenHeightDp < 520
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(color(M.attr.colorSurface))
        }
        root.addView(bar(why, status), full())
        pad = null
        root.addView(if (why.isEmpty() && status.host != null) controls(wide) else ScrollView(this).apply {
            isFillViewport = true
            addView(if (why.isEmpty()) hosts(status) else blocked(why))
        }, LinearLayout.LayoutParams(-1, 0, 1f))
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            insets
        }
        setContentView(root)
        ViewCompat.requestApplyInsets(root)
    }

    private fun bar(why: String, status: InputStatus) = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = dp(64)
        setPadding(dp(8), dp(4), dp(8), dp(4))
        addView(iconButton(R.drawable.ic_back, getString(A.string.abc_action_bar_up_description)) { finish() })
        val name = column()
        name.addView(text(getString(R.string.input_title), M.style.TextAppearance_Material3_TitleLarge).apply { ViewCompat.setAccessibilityHeading(this, true) })
        if (why.isEmpty()) name.addView(text(said(status), M.style.TextAppearance_Material3_BodyMedium, muted = true).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            if (status.host != null) setTextColor(ContextCompat.getColor(context, R.color.live))
        })
        addView(name, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(8); marginEnd = dp(8) })
        if (why.isEmpty() && status.host != null) addView(iconButton(R.drawable.ic_bluetooth, getString(R.string.input_choose_host)) { chooseHost() })
        if (why.isEmpty()) addView(iconButton(R.drawable.ic_more, getString(R.string.input_more)) {}.apply { setOnClickListener(::options) })
    }

    private fun said(status: InputStatus): String {
        status.host?.let { return getString(R.string.input_connected, it.name) }
        val called = status.hosts.firstOrNull { it.address == status.connecting } ?: return getString(R.string.input_no_host)
        return getString(R.string.input_connecting, called.name)
    }

    // Before a device is connected

    private fun page() = column().apply { setPadding(dp(20), dp(12), dp(20), dp(32)) }

    private fun blocked(why: String) = page().apply {
        val message = when (why) {
            "old_android" -> R.string.input_old_android
            "no_bluetooth" -> R.string.input_no_bluetooth
            "off" -> R.string.input_off
            "permission" -> R.string.input_permission
            "unsupported" -> R.string.input_unsupported
            "taken" -> R.string.input_taken
            else -> R.string.input_starting
        }
        addView(text(getString(message), M.style.TextAppearance_Material3_BodyLarge), full(top = 8))
        when (why) {
            "off" -> addView(filled(R.string.input_turn_on) { ask(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE)) }, full(top = 20))
            "permission" -> addView(filled(R.string.permission_allow) {
                if (refused) runCatching { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))) }
                else permission.launch(BluetoothKeyboard.permissions())
            }, full(top = 20))
            "taken" -> addView(filled(R.string.input_try_again) { InputService.start(context) }, full(top = 20))
        }
    }

    private fun hosts(status: InputStatus) = page().apply {
        addView(text(getString(R.string.input_connect_title), M.style.TextAppearance_Material3_TitleMedium), full(top = 8))
        addView(text(getString(R.string.input_connect_steps, deviceName()), M.style.TextAppearance_Material3_BodyLarge, muted = true).apply {
            setLineSpacing(0f, 1.25f)
        }, full(top = 8))
        addView(filled(R.string.input_visible) { visible() }, full(top = 20))
        if (status.hosts.isEmpty()) return@apply
        addView(text(getString(R.string.input_known), M.style.TextAppearance_Material3_LabelLarge).apply {
            setTextColor(color(A.attr.colorPrimary))
            ViewCompat.setAccessibilityHeading(this, true)
        }, full(top = 32))
        status.hosts.forEach { host ->
            addView(LinearLayout(context).apply {
                gravity = Gravity.CENTER_VERTICAL
                minimumHeight = dp(60)
                setPadding(dp(16), dp(8), dp(16), dp(8))
                background = pressable(color(M.attr.colorSurfaceContainer), 20)
                addView(icon(R.drawable.ic_bluetooth, color(M.attr.colorOnSurfaceVariant)), LinearLayout.LayoutParams(dp(24), dp(24)))
                addView(text(if (host.address == status.connecting) getString(R.string.input_connecting, host.name) else host.name,
                    M.style.TextAppearance_Material3_BodyLarge), LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(16) })
                setOnClickListener { BluetoothKeyboard.connect(host.address) }
            }, full(top = 8))
        }
        addView(text(getString(R.string.input_known_hint), M.style.TextAppearance_Material3_BodyMedium, muted = true), full(top = 12))
    }

    @SuppressLint("MissingPermission")
    private fun deviceName() = runCatching { ContextCompat.getSystemService(this, android.bluetooth.BluetoothManager::class.java)?.adapter?.name }.getOrNull()
        ?: android.os.Build.MODEL

    private fun visible() = ask(Intent(BluetoothAdapter.ACTION_REQUEST_DISCOVERABLE).putExtra(BluetoothAdapter.EXTRA_DISCOVERABLE_DURATION, 180))

    private fun ask(intent: Intent) { runCatching { system.launch(intent) } }

    private fun chooseHost() {
        val status = BluetoothKeyboard.status
        val others = status.hosts.filter { it.address != status.host?.address }
        MaterialAlertDialogBuilder(this).setTitle(R.string.input_choose_host)
            .setItems((others.map { it.name } + getString(R.string.input_new_host)).toTypedArray()) { _, index ->
                others.getOrNull(index)?.let { BluetoothKeyboard.connect(it.address) } ?: visible()
            }
            .setNeutralButton(R.string.input_disconnect) { _, _ -> BluetoothKeyboard.disconnect() }
            .setNegativeButton(android.R.string.cancel, null).show()
    }

    private fun options(anchor: View) {
        PopupMenu(this, anchor).apply {
            menu.add(0, 1, 0, R.string.input_layout)
            menu.add(0, 2, 1, R.string.input_speed)
            menu.add(0, 3, 2, R.string.input_stay).apply { isCheckable = true; isChecked = prefs.stay }
            menu.add(0, 4, 3, R.string.input_turn_off)
            setOnMenuItemClickListener {
                when (it.itemId) {
                    1 -> pick(R.string.input_layout, KeyLayout.entries.map { layout -> layout.label }, prefs.layout.ordinal) { index -> prefs.layout = KeyLayout.entries[index] }
                    2 -> pick(R.string.input_speed, listOf(R.string.input_slow, R.string.input_normal, R.string.input_fast).map(::getString), SPEEDS.indexOf(prefs.speed)) { index ->
                        prefs.speed = SPEEDS[index]
                    }
                    3 -> prefs.stay = !prefs.stay
                    4 -> { InputService.stop(this@InputActivity); finish() }
                }
                true
            }
        }.show()
    }

    private fun pick(@StringRes title: Int, options: List<String>, selected: Int, picked: (Int) -> Unit) {
        MaterialAlertDialogBuilder(this).setTitle(title)
            .setSingleChoiceItems(options.toTypedArray(), selected) { dialog, index -> dialog.dismiss(); picked(index) }
            .setNegativeButton(android.R.string.cancel, null).show()
    }

    // Once connected

    private fun controls(wide: Boolean): View {
        modKeys.clear()
        val surface = Pad(this)
        pad = surface
        val clicks = LinearLayout(this).apply {
            listOf(Triple("left", R.string.input_left, 3f), Triple("middle", R.string.input_middle, 1f), Triple("right", R.string.input_right, 3f)).forEach { (button, label, weight) ->
                addView(clicker(button, getString(label)), LinearLayout.LayoutParams(0, dp(56), weight).apply { if (childCount > 0) marginStart = dp(8) })
            }
        }
        val keys = strip {
            add(iconKey(R.drawable.ic_keyboard, getString(R.string.input_type), strong = true) { showKeyboard() })
            listOf("esc" to "Esc", "tab" to "Tab").forEach { (key, label) -> add(textKey(label) { press(key) }) }
            listOf("ctrl" to "Ctrl", "alt" to "Alt", "shift" to "Shift", "win" to "Win ⌘").forEach { (key, label) ->
                add(textKey(label) { if (!mods.remove(key)) mods += key; paintMods() }.also { modKeys[key] = it })
            }
            listOf("enter" to "Enter", "backspace" to "⌫", "delete" to "Del", "home" to "Home", "end" to "End", "pageup" to "PgUp", "pagedown" to "PgDn")
                .forEach { (key, label) -> add(textKey(label) { press(key) }) }
            (1..12).forEach { add(textKey("F$it") { press("f$it") }) }
        }
        val media = strip {
            listOf(Triple("left", R.string.key_left, 180f), Triple("up", R.string.key_up, 270f), Triple("down", R.string.key_down, 90f), Triple("right", R.string.key_right, 0f))
                .forEach { (key, label, turn) -> add(iconKey(R.drawable.ic_chevron, getString(label), turn = turn, repeats = true) { press(key) }) }
            listOf(Triple("back", R.string.key_back, R.drawable.ic_back), Triple("home", R.string.key_home, R.drawable.ic_home),
                Triple("previous", R.string.key_previous, R.drawable.ic_previous), Triple("play_pause", R.string.key_play_pause, R.drawable.ic_play_pause),
                Triple("next", R.string.key_next, R.drawable.ic_next), Triple("mute", R.string.key_mute, R.drawable.ic_volume_off),
                Triple("volume_down", R.string.key_volume_down, R.drawable.ic_volume_down), Triple("volume_up", R.string.key_volume_up, R.drawable.ic_volume_up))
                .forEach { (key, label, picture) -> add(iconKey(picture, getString(label), repeats = key.startsWith("volume")) { BluetoothKeyboard.media(key) }) }
        }
        paintMods()
        val side = column().apply {
            if (wide) gravity = Gravity.BOTTOM
            addView(clicks, full())
            addView(keys, full(top = 8))
            addView(media, full(top = 8))
        }
        return LinearLayout(this).apply {
            orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            setPadding(dp(12), dp(4), dp(12), dp(12))
            addView(surface, if (wide) LinearLayout.LayoutParams(0, -1, 1f) else LinearLayout.LayoutParams(-1, 0, 1f))
            addView(side, if (wide) LinearLayout.LayoutParams(0, -1, 1f).apply { marginStart = dp(12) } else full(top = 8))
        }
    }

    private fun strip(fill: MutableList<View>.() -> Unit) = HorizontalScrollView(this).apply {
        isHorizontalScrollBarEnabled = false
        addView(LinearLayout(context).apply {
            buildList(fill).forEachIndexed { index, key -> addView(key, LinearLayout.LayoutParams(-2, dp(48)).apply { if (index > 0) marginStart = dp(6) }) }
        })
    }

    private fun textKey(label: String, tap: () -> Unit) = text(label, M.style.TextAppearance_Material3_LabelLarge).apply {
        gravity = Gravity.CENTER
        minWidth = dp(52)
        setPadding(dp(12), 0, dp(12), 0)
        background = pressable(color(M.attr.colorSurfaceContainerHigh), 14)
        setOnClickListener { it.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP); tap() }
    }

    private fun iconKey(@DrawableRes picture: Int, label: String, turn: Float = 0f, strong: Boolean = false, repeats: Boolean = false, tap: () -> Unit) = ImageButton(this).apply {
        setImageResource(picture)
        imageTintList = ColorStateList.valueOf(color(if (strong) M.attr.colorOnPrimary else M.attr.colorOnSurface))
        background = pressable(color(if (strong) A.attr.colorPrimary else M.attr.colorSurfaceContainerHigh), 14)
        rotation = turn
        minimumWidth = dp(56)
        contentDescription = label
        setOnClickListener { it.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP); tap() }
        if (repeats) setOnLongClickListener { view ->
            val again = object : Runnable {
                override fun run() {
                    if (!view.isPressed || !view.isAttachedToWindow) return
                    tap()
                    view.postDelayed(this, 110)
                }
            }
            view.post(again)
            true
        }
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun clicker(button: String, label: String) = View(this).apply {
        contentDescription = label
        isFocusable = true
        background = pressable(color(M.attr.colorSurfaceContainerHigh), 14)
        // Held down it drags, so it follows the finger. A keyboard or a screen reader gets the plain click.
        setOnClickListener { BluetoothKeyboard.click(button, "click") }
        setOnTouchListener { view, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    view.isPressed = true
                    view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                    BluetoothKeyboard.click(button, "down")
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    view.isPressed = false
                    BluetoothKeyboard.click(button, "up")
                }
            }
            true
        }
    }

    private fun paintMods() = modKeys.forEach { (key, view) ->
        val on = key in mods
        view.isSelected = on
        view.background = pressable(color(if (on) A.attr.colorPrimary else M.attr.colorSurfaceContainerHigh), 14)
        (view as TextView).setTextColor(color(if (on) M.attr.colorOnPrimary else M.attr.colorOnSurface))
    }

    /** Ctrl, Alt and the others wait for the next key, then let go. */
    private fun press(key: String) {
        BluetoothKeyboard.keys((mods + key).joinToString("+"))
        if (mods.isEmpty()) return
        mods.clear()
        paintMods()
    }

    private fun write(text: String) {
        if (mods.isEmpty() || text.length != 1) BluetoothKeyboard.type(text)
        else press(if (text == " ") "space" else text)
    }

    private fun showKeyboard() {
        val surface = pad ?: return
        surface.requestFocus()
        ContextCompat.getSystemService(this, InputMethodManager::class.java)?.showSoftInput(surface, 0)
    }

    /** The trackpad, which also takes what the on-screen keyboard or a real one types. */
    private inner class Pad(context: Context) : FrameLayout(context), PadGesture.Out {
        private val gesture = PadGesture(this)
        private val density = resources.displayMetrics.density

        init {
            background = rounded(color(M.attr.colorSurfaceContainer), 24)
            isFocusable = true
            isFocusableInTouchMode = true
            contentDescription = getString(R.string.input_pad)
            addView(text(getString(R.string.input_pad_hint), M.style.TextAppearance_Material3_BodyMedium, muted = true).apply {
                gravity = Gravity.CENTER
                setPadding(dp(24), dp(12), dp(24), dp(12))
            }, LayoutParams(-2, -2, Gravity.CENTER))
        }

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouchEvent(event: MotionEvent): Boolean {
            val index = event.actionIndex
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN ->
                    gesture.down(event.getPointerId(index), event.getX(index) / density, event.getY(index) / density, event.eventTime)
                MotionEvent.ACTION_MOVE -> for (finger in 0 until event.pointerCount)
                    gesture.move(event.getPointerId(finger), event.getX(finger) / density, event.getY(finger) / density)
                MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> gesture.up(event.getPointerId(index), event.eventTime)
                MotionEvent.ACTION_CANCEL -> gesture.cancel()
            }
            return true
        }

        override fun move(x: Float, y: Float) {
            val gain = prefs.speed * (1 + minOf(1.5f, hypot(x, y) / 20))
            BluetoothKeyboard.move(x * gain, y * gain)
        }

        override fun scroll(x: Float, y: Float) = BluetoothKeyboard.scroll(-x / 18, y / 18)

        override fun click(button: String, hold: String) {
            if (hold != "up") performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
            BluetoothKeyboard.click(button, hold)
        }

        override fun onCheckIsTextEditor() = true

        override fun onCreateInputConnection(info: EditorInfo): InputConnection {
            // Without suggestions, most keyboards hand over each letter as it is typed.
            info.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            info.imeOptions = EditorInfo.IME_FLAG_NO_FULLSCREEN or EditorInfo.IME_FLAG_NO_EXTRACT_UI or EditorInfo.IME_FLAG_NO_ENTER_ACTION or
                EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
            return Typing(this)
        }

        override fun onKeyDown(code: Int, event: KeyEvent): Boolean {
            val key = KEYS[code]
            val held = listOfNotNull("ctrl".takeIf { event.isCtrlPressed }, "alt".takeIf { event.isAltPressed && !event.isAltGr() }, "win".takeIf { event.isMetaPressed })
            when {
                key != null -> press((held + listOfNotNull("shift".takeIf { event.isShiftPressed }) + key).joinToString("+"))
                held.isNotEmpty() -> event.getUnicodeChar(0).takeIf { it > 0 }?.let { press((held + it.toChar().toString()).joinToString("+")) } ?: return super.onKeyDown(code, event)
                event.unicodeChar > 0 -> write(event.unicodeChar.toChar().toString())
                else -> return super.onKeyDown(code, event)
            }
            return true
        }

        private fun KeyEvent.isAltGr() = metaState and KeyEvent.META_ALT_RIGHT_ON != 0
    }

    private inner class Typing(private val surface: Pad) : BaseInputConnection(surface, false) {
        private var word = ""

        private fun change(next: String) {
            val (erased, added) = typedChange(word, next)
            repeat(erased) { BluetoothKeyboard.keys("backspace") }
            if (added.isNotEmpty()) write(added)
        }

        override fun setComposingText(text: CharSequence, cursor: Int) = true.also { change(text.toString()); word = text.toString() }
        override fun commitText(text: CharSequence, cursor: Int) = true.also { change(text.toString()); word = "" }
        override fun finishComposingText() = true.also { word = "" }
        override fun setComposingRegion(start: Int, end: Int) = true
        override fun deleteSurroundingTextInCodePoints(before: Int, after: Int) = deleteSurroundingText(before, after)
        override fun deleteSurroundingText(before: Int, after: Int): Boolean {
            repeat(before.coerceIn(0, 100)) { BluetoothKeyboard.keys("backspace") }
            repeat(after.coerceIn(0, 100)) { BluetoothKeyboard.keys("delete") }
            return true
        }
        override fun performEditorAction(action: Int) = true.also { press("enter") }
        override fun sendKeyEvent(event: KeyEvent) = event.action != KeyEvent.ACTION_DOWN || surface.onKeyDown(event.keyCode, event)
    }

    // View helpers

    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

    private fun text(value: String, @StyleRes style: Int, muted: Boolean = false) = TextView(this).apply {
        TextViewCompat.setTextAppearance(this, style)
        text = value
        setTextColor(color(if (muted) M.attr.colorOnSurfaceVariant else M.attr.colorOnSurface))
    }

    private fun icon(@DrawableRes picture: Int, tint: Int) = ImageView(this).apply {
        setImageResource(picture)
        imageTintList = ColorStateList.valueOf(tint)
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    private fun iconButton(@DrawableRes picture: Int, label: String, click: () -> Unit) = ImageButton(this).apply {
        setImageResource(picture)
        imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurface))
        background = pressable(Color.TRANSPARENT, 24)
        contentDescription = label
        layoutParams = LinearLayout.LayoutParams(dp(48), dp(48))
        setOnClickListener { click() }
    }

    private fun filled(@StringRes title: Int, click: () -> Unit) = MaterialButton(this).apply {
        setText(title)
        insetTop = 0
        insetBottom = 0
        minHeight = dp(52)
        setOnClickListener { click() }
    }

    private fun pressable(fill: Int, radius: Int): Drawable {
        val ring = StateListDrawable().apply { addState(intArrayOf(android.R.attr.state_focused), rounded(Color.TRANSPARENT, radius, color(A.attr.colorPrimary))) }
        return LayerDrawable(arrayOf(RippleDrawable(ColorStateList.valueOf(color(A.attr.colorControlHighlight)), rounded(fill, radius), rounded(Color.WHITE, radius)), ring))
    }

    private fun rounded(fill: Int, radius: Int, stroke: Int? = null) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = dp(radius).toFloat()
        if (stroke != null) setStroke(dp(2), stroke)
    }

    private fun color(@AttrRes attr: Int) = MaterialColors.getColor(this, attr, Color.MAGENTA)
    private fun full(top: Int = 0) = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(top) }
    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()

    private companion object {
        val SPEEDS = listOf(1f, 1.5f, 2.5f)
        val KEYS = mapOf(KeyEvent.KEYCODE_ENTER to "enter", KeyEvent.KEYCODE_NUMPAD_ENTER to "enter", KeyEvent.KEYCODE_DEL to "backspace", KeyEvent.KEYCODE_FORWARD_DEL to "delete",
            KeyEvent.KEYCODE_TAB to "tab", KeyEvent.KEYCODE_ESCAPE to "esc", KeyEvent.KEYCODE_SPACE to "space", KeyEvent.KEYCODE_DPAD_LEFT to "left", KeyEvent.KEYCODE_DPAD_RIGHT to "right",
            KeyEvent.KEYCODE_DPAD_UP to "up", KeyEvent.KEYCODE_DPAD_DOWN to "down", KeyEvent.KEYCODE_MOVE_HOME to "home", KeyEvent.KEYCODE_MOVE_END to "end",
            KeyEvent.KEYCODE_PAGE_UP to "pageup", KeyEvent.KEYCODE_PAGE_DOWN to "pagedown", KeyEvent.KEYCODE_INSERT to "insert") +
            (1..12).associate { KeyEvent.KEYCODE_F1 + it - 1 to "f$it" }
    }
}
