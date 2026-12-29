package com.dashhub.companion

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothClass
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothHidDevice
import android.bluetooth.BluetoothHidDeviceAppSdpSettings
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.annotation.RequiresApi
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CopyOnWriteArraySet
import java.util.concurrent.Executors

internal data class InputHost(val address: String, val name: String)

/** [why] is one of the reasons DashHub knows, empty once the keyboard is ready. */
internal data class InputStatus(val why: String = "stopped", val host: InputHost? = null, val connecting: String? = null, val hosts: List<InputHost> = emptyList()) {
    fun json() = JSONObject().put("ready", why.isEmpty()).put("why", why).put("host", host?.address.orEmpty())
        .put("hosts", JSONArray(hosts.map { JSONObject().put("address", it.address).put("name", it.name) }))
}

internal class InputPreferences(private val context: Context) {
    private val store = context.getSharedPreferences("dashhub_input", Context.MODE_PRIVATE)
    var on: Boolean
        get() = store.getBoolean("on", false)
        set(value) = store.edit().putBoolean("on", value).apply()
    /** Buttons of the dashboard need the keyboard while its own screen is closed. Alone, it stops with that screen. */
    var stay: Boolean
        get() = store.getBoolean("stay", PanelPreferences(context).session() != null)
        set(value) = store.edit().putBoolean("stay", value).apply()
    var host: String?
        get() = store.getString("host", null)
        set(value) = store.edit().putString("host", value).apply()
    var speed: Float
        get() = store.getFloat("speed", 1.5f)
        set(value) = store.edit().putFloat("speed", value).apply()
    var layout: KeyLayout
        get() = KeyLayout.entries.firstOrNull { it.name == store.getString("layout", null) }
            ?: java.util.Locale.getDefault().let { KeyLayout.forLocale(it.language, it.country) }
        set(value) = store.edit().putString("layout", value.name).apply()
}

/** Headphones, watches and mice are paired too, but none of them can be typed on. */
internal fun controllable(major: Int, device: Int) = when (major) {
    BluetoothClass.Device.Major.PERIPHERAL, BluetoothClass.Device.Major.WEARABLE, BluetoothClass.Device.Major.HEALTH, BluetoothClass.Device.Major.IMAGING -> false
    BluetoothClass.Device.Major.AUDIO_VIDEO -> device >= BluetoothClass.Device.AUDIO_VIDEO_SET_TOP_BOX && device != BluetoothClass.Device.AUDIO_VIDEO_HIFI_AUDIO
    else -> true
}

/** This device as a Bluetooth keyboard and mouse. State lives on the main thread, reports leave from their own. */
internal object BluetoothKeyboard {
    @Volatile var status = InputStatus()
        private set
    val watchers = CopyOnWriteArraySet<() -> Unit>()
    private val main = Handler(Looper.getMainLooper())
    private var link: HidLink? = null

    fun missing(context: Context): String = when {
        Build.VERSION.SDK_INT < 28 -> "old_android"
        !context.packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH) -> "no_bluetooth"
        permissions().any { ContextCompat.checkSelfPermission(context, it) != PackageManager.PERMISSION_GRANTED } -> "permission"
        else -> ""
    }

    fun permissions() = if (Build.VERSION.SDK_INT >= 31) arrayOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_ADVERTISE) else emptyArray()

    fun start(context: Context) {
        val why = missing(context)
        if (why.isNotEmpty() || Build.VERSION.SDK_INT < 28) return say(InputStatus(why))
        (link ?: HidLink(context.applicationContext, main, ::say).also { link = it }).open()
    }

    fun stop() {
        if (Build.VERSION.SDK_INT >= 28) link?.close()
        link = null
        say(InputStatus())
    }

    private fun say(next: InputStatus) {
        if (status == next) return
        status = next
        watchers.forEach { it() }
    }

    fun connect(address: String) { main.post { if (Build.VERSION.SDK_INT >= 28) link?.choose(address) } }
    fun disconnect() { main.post { if (Build.VERSION.SDK_INT >= 28) link?.leave() } }
    fun type(text: String) { if (Build.VERSION.SDK_INT >= 28) link?.type(text) }
    fun keys(combo: String) { if (Build.VERSION.SDK_INT >= 28) link?.keys(combo) }
    fun media(key: String) { if (Build.VERSION.SDK_INT >= 28) link?.media(key) }
    fun click(button: String, hold: String) { if (Build.VERSION.SDK_INT >= 28) link?.click(button, hold) }
    fun move(x: Float, y: Float) { if (Build.VERSION.SDK_INT >= 28) link?.move(x, y) }
    fun scroll(x: Float, y: Float) { if (Build.VERSION.SDK_INT >= 28) link?.scroll(x, y) }
    /** Lets go of everything: a key left down on the other device would repeat for ever. */
    fun release() { if (Build.VERSION.SDK_INT >= 28) link?.release() }
}

@RequiresApi(28)
@SuppressLint("MissingPermission")
private class HidLink(private val context: Context, private val main: Handler, private val say: (InputStatus) -> Unit) {
    private val adapter = ContextCompat.getSystemService(context, BluetoothManager::class.java)?.adapter
    private val prefs = InputPreferences(context)
    private val sender = Executors.newSingleThreadExecutor()
    @Volatile private var proxy: BluetoothHidDevice? = null
    @Volatile private var host: BluetoothDevice? = null
    @Volatile private var epoch = 0
    private var why = "stopped"
    private var registered = false
    private var listening = false
    private var closed = false
    private var connecting: String? = null
    private var tries = 0
    private var buttons = 0
    private val drift = FloatArray(4)
    private var drifting = false

    private val radio = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                BluetoothAdapter.ACTION_STATE_CHANGED -> when (intent.getIntExtra(BluetoothAdapter.EXTRA_STATE, 0)) {
                    BluetoothAdapter.STATE_ON -> open()
                    BluetoothAdapter.STATE_OFF, BluetoothAdapter.STATE_TURNING_OFF -> {
                        // Android calls a proxy that stays open back by itself, next to the one asked for when Bluetooth returns.
                        proxy?.let { adapter?.closeProfileProxy(BluetoothProfile.HID_DEVICE, it) }
                        proxy = null
                        registered = false
                        lost()
                        tell("off")
                    }
                }
                BluetoothDevice.ACTION_BOND_STATE_CHANGED -> {
                    @Suppress("DEPRECATION")
                    val device = intent.getParcelableExtra<BluetoothDevice>(BluetoothDevice.EXTRA_DEVICE)
                    // The device that was just paired is the one to control. Most connect by themselves, the others are called.
                    if (intent.getIntExtra(BluetoothDevice.EXTRA_BOND_STATE, 0) == BluetoothDevice.BOND_BONDED && host == null && device != null && usable(device)) {
                        prefs.host = device.address
                        tries = 0
                        retry(3_000)
                    }
                    tell(why)
                }
            }
        }
    }
    private val service = object : BluetoothProfile.ServiceListener {
        override fun onServiceConnected(profile: Int, found: BluetoothProfile) {
            main.removeCallbacks(silent)
            if (closed) return adapter?.closeProfileProxy(BluetoothProfile.HID_DEVICE, found) ?: Unit
            proxy = found as BluetoothHidDevice
            register()
        }

        override fun onServiceDisconnected(profile: Int) {
            proxy = null
            registered = false
            lost()
            tell("off")
        }
    }
    // Some makers leave this part of Android out: the service then never answers.
    private val silent = Runnable { if (proxy == null) tell("unsupported") }
    private val reconnect = Runnable { call() }

    private val callback = object : BluetoothHidDevice.Callback() {
        override fun onAppStatusChanged(plugged: BluetoothDevice?, on: Boolean) {
            registered = on
            if (!on) {
                lost()
                if (!closed) tell(if (adapter?.isEnabled == true) "taken" else "off")
                return
            }
            tell("")
            tries = 0
            retry(300)
        }

        override fun onConnectionStateChanged(device: BluetoothDevice, state: Int) {
            when (state) {
                BluetoothProfile.STATE_CONNECTED -> {
                    main.removeCallbacks(reconnect)
                    host = device
                    connecting = null
                    tries = 0
                    prefs.host = device.address
                    release()
                }
                BluetoothProfile.STATE_CONNECTING -> connecting = device.address
                BluetoothProfile.STATE_DISCONNECTED -> {
                    if (connecting == device.address) connecting = null
                    if (host == device) lost()
                    if (host == null && prefs.host != null) retry(if (prefs.host == device.address) 4_000 else 300)
                }
            }
            tell(why)
        }

        override fun onGetReport(device: BluetoothDevice, type: Byte, id: Byte, size: Int) {
            val empty = when (id.toInt()) {
                REPORT_KEYS -> keyReport(0, emptyList())
                REPORT_MOUSE -> mouseReport(0)
                REPORT_MEDIA -> mediaReport(0)
                else -> null
            }
            if (empty == null) proxy?.reportError(device, BluetoothHidDevice.ERROR_RSP_INVALID_RPT_ID) else proxy?.replyReport(device, type, id, empty)
        }

        override fun onSetReport(device: BluetoothDevice, type: Byte, id: Byte, data: ByteArray) {
            proxy?.reportError(device, BluetoothHidDevice.ERROR_RSP_SUCCESS)
        }
    }

    fun open() {
        val adapter = adapter ?: return tell("no_bluetooth")
        if (!listening) {
            listening = true
            val filter = IntentFilter(BluetoothAdapter.ACTION_STATE_CHANGED).apply { addAction(BluetoothDevice.ACTION_BOND_STATE_CHANGED) }
            ContextCompat.registerReceiver(context, radio, filter, ContextCompat.RECEIVER_EXPORTED)
        }
        if (!adapter.isEnabled) return tell("off")
        if (registered) {
            tell("")
            if (host == null) { tries = 0; retry(0) }
            return
        }
        if (proxy != null) return register()
        main.removeCallbacks(silent)
        if (runCatching { adapter.getProfileProxy(context, service, BluetoothProfile.HID_DEVICE) }.getOrDefault(false)) main.postDelayed(silent, 5_000)
        else tell("unsupported")
    }

    private fun register() {
        if (registered) return
        val about = BluetoothHidDeviceAppSdpSettings("DashHub", "Keyboard and mouse", "DashHub", BluetoothHidDevice.SUBCLASS1_COMBO, HID_DESCRIPTOR)
        if (!runCatching { proxy?.registerApp(about, null, null, context.mainExecutor, callback) == true }.getOrDefault(false)) tell("taken")
    }

    fun close() {
        closed = true
        main.removeCallbacks(silent)
        main.removeCallbacks(reconnect)
        if (listening) context.unregisterReceiver(radio)
        release()
        // Behind the release, so that the other device gets it first.
        runCatching {
            sender.execute {
                val open = proxy ?: return@execute
                runCatching { host?.let(open::disconnect); open.unregisterApp() }
                adapter?.closeProfileProxy(BluetoothProfile.HID_DEVICE, open)
            }
        }
        sender.shutdown()
    }

    private fun name(device: BluetoothDevice) = (if (Build.VERSION.SDK_INT >= 30) device.alias else device.name)?.takeIf(String::isNotBlank) ?: device.address

    private fun usable(device: BluetoothDevice) = device.bluetoothClass?.let { controllable(it.majorDeviceClass, it.deviceClass) } != false

    private fun tell(reason: String) {
        why = reason
        val on = runCatching { adapter?.isEnabled == true }.getOrDefault(false)
        val hosts = if (!on) emptyList() else runCatching {
            adapter!!.bondedDevices.filter { usable(it) || it.address == prefs.host }.map { InputHost(it.address, name(it)) }.sortedBy { it.name.lowercase() }
        }.getOrDefault(emptyList())
        say(InputStatus(reason, host?.let { InputHost(it.address, name(it)) }, connecting, hosts))
    }

    private fun lost() {
        host = null
        connecting = null
        epoch++
        runCatching { sender.execute { buttons = 0 } }
    }

    private fun retry(delay: Long) {
        main.removeCallbacks(reconnect)
        main.postDelayed(reconnect, delay)
    }

    /** Calls the last device back. One that sleeps or is out of reach is not called for ever, opening the screen starts again. */
    private fun call() {
        val address = prefs.host ?: return
        if (closed || !registered || host != null || tries >= 20) return
        val device = runCatching { adapter?.bondedDevices?.firstOrNull { it.address == address } }.getOrNull() ?: return
        tries++
        if (runCatching { proxy?.connect(device) == true }.getOrDefault(false)) connecting = address
        tell(why)
        retry(15_000)
    }

    fun choose(address: String) {
        prefs.host = address
        tries = 0
        val current = host
        if (current == null) return retry(0)
        if (current.address == address) return
        release()
        // The next one is called once this one has hung up.
        sender.execute { runCatching { proxy?.disconnect(current) } }
    }

    fun leave() {
        prefs.host = null
        main.removeCallbacks(reconnect)
        release()
        val current = host ?: return
        sender.execute { runCatching { proxy?.disconnect(current) } }
    }

    // Reports

    private fun send(id: Int, data: ByteArray) {
        val device = host ?: return
        runCatching { proxy?.sendReport(device, id, data) }
    }

    /** What was asked before a release or a lost device never plays afterwards. */
    private fun later(job: () -> Unit) {
        val asked = epoch
        runCatching { sender.execute { if (asked == epoch) job() } }
    }

    private fun press(mods: Int, keys: List<Int>) {
        send(REPORT_KEYS, keyReport(mods, keys))
        Thread.sleep(PACE)
        send(REPORT_KEYS, keyReport(0, emptyList()))
        Thread.sleep(PACE)
    }

    fun type(text: String) = strokes(text.take(1_000), prefs.layout).forEach { later { press(it.mods, listOf(it.key)) } }

    fun keys(combo: String) {
        val wanted = shortcut(combo, prefs.layout) ?: return
        later {
            if (wanted.media != null) tap(wanted.media)
            if (wanted.keys.isNotEmpty() || wanted.media == null) press(wanted.mods, wanted.keys)
        }
    }

    fun media(key: String) {
        val usage = MEDIA_USAGES[key] ?: return
        later { tap(usage) }
    }

    private fun tap(usage: Int) {
        send(REPORT_MEDIA, mediaReport(usage))
        Thread.sleep(PACE)
        send(REPORT_MEDIA, mediaReport(0))
        Thread.sleep(PACE)
    }

    fun click(button: String, hold: String) {
        val bit = when (button) { "left" -> 1; "right" -> 2; "middle" -> 4; else -> return }
        later {
            if (hold != "up") { buttons = buttons or bit; send(REPORT_MOUSE, mouseReport(buttons)) }
            if (hold == "click") Thread.sleep(PACE)
            if (hold != "down") { buttons = buttons and bit.inv(); send(REPORT_MOUSE, mouseReport(buttons)) }
        }
    }

    fun move(x: Float, y: Float) = drift(0, x, y)
    fun scroll(x: Float, y: Float) = drift(2, x, y)

    // A finger moves faster than Bluetooth sends: what waits adds up into the next report.
    private fun drift(at: Int, x: Float, y: Float) {
        synchronized(drift) {
            drift[at] += x
            drift[at + 1] += y
            if (drifting) return
            drifting = true
        }
        runCatching {
            sender.execute {
                val whole = synchronized(drift) {
                    drifting = false
                    IntArray(4) { drift[it].toInt() }.also { taken -> taken.forEachIndexed { index, value -> drift[index] -= value.toFloat() } }
                }
                splitMove(whole[0].coerceIn(-4000, 4000), whole[1].coerceIn(-4000, 4000)).forEach { (dx, dy) -> send(REPORT_MOUSE, mouseReport(buttons, dx, dy)) }
                if (whole[2] != 0 || whole[3] != 0)
                    send(REPORT_MOUSE, mouseReport(buttons, 0, 0, whole[3].coerceIn(-127, 127), whole[2].coerceIn(-127, 127)))
            }
        }
    }

    fun release() {
        epoch++
        synchronized(drift) { drift.fill(0f) }
        runCatching {
            sender.execute {
                buttons = 0
                send(REPORT_KEYS, keyReport(0, emptyList()))
                send(REPORT_MEDIA, mediaReport(0))
                send(REPORT_MOUSE, mouseReport(0))
            }
        }
    }

    private companion object { const val PACE = 9L }
}
