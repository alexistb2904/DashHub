package com.dashhub.companion

import androidx.core.content.ContextCompat
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import kotlin.math.roundToInt

internal data class CompanionSession(val origin: String, val id: String, val token: String)
internal class CompanionHttpError(val status: Int) : Exception()

internal object CompanionClient {
    private val receipts = java.util.concurrent.Executors.newSingleThreadExecutor()

    fun sendReceipt(session: CompanionSession, state: JSONObject, settings: JSONObject, ack: Long, action: PanelActionAck) {
        receipts.execute { runCatching { sync(session, state, settings, ack, action) } }
    }

    fun sendSensors(session: CompanionSession, values: JSONObject) {
        receipts.execute { runCatching { post(session.origin, "/api/companion/sensors", session.token, values) } }
    }

    /** The status of the PC's ping, 0 when it cannot be reached. */
    fun ping(address: URI, cookie: String? = null, timeout: Int = 1800): Int = runCatching {
        val conn = URL(address.resolve("/api/ping").toString()).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "HEAD"
            conn.instanceFollowRedirects = false
            conn.connectTimeout = timeout
            conn.readTimeout = timeout
            conn.useCaches = false
            if (cookie != null) conn.setRequestProperty("Cookie", cookie)
            conn.responseCode
        } finally {
            conn.disconnect()
        }
    }.getOrDefault(0)

    /** [previous] is this phone's token for the same PC: pairing again then keeps its place there. */
    fun pair(link: PairingLink, previous: String? = null): CompanionSession {
        val result = post(link.origin, "/api/companion/pair", previous, JSONObject().apply {
            put("ticket", link.ticket)
            val model = Build.MODEL.take(80).ifBlank { "Android" }
            put("name", model)
            put("model", model)
        })
        val id = result.getString("id")
        val token = result.getString("token")
        require(id.matches(Regex("[A-Za-z0-9_-]{1,128}")))
        require(token.matches(Regex("[A-Za-z0-9_-]{20,128}")))
        return CompanionSession(link.origin, id, token)
    }

    /** Whether the machine at [origin] is the PC this phone is paired with. The token itself is never sent to find out. */
    fun proves(origin: String, session: CompanionSession): Boolean = runCatching {
        val nonce = newNonce()
        val authority = URI(origin).rawAuthority
        val reply = post(origin, "/api/companion/find", null, JSONObject().put("id", session.id).put("nonce", nonce))
        proofMatches(reply.optString("proof"), session.token, nonce, authority)
    }.getOrDefault(false)

    /** With [wait], the PC holds the answer until it changes something for this device, up to that many seconds. */
    fun sync(session: CompanionSession, state: JSONObject, settings: JSONObject, ack: Long, action: PanelActionAck? = null, wait: Int = 0): JSONObject =
        post(session.origin, "/api/companion/sync", session.token, JSONObject().apply {
            put("state", state)
            put("settings", settings)
            put("ack", ack)
            if (wait > 0) put("wait", wait)
            if (action != null) put("actionAck", JSONObject().put("id", action.id).put("result", action.result))
        }, if (wait > 0) (wait + 8) * 1000 else 2400)

    /** With [wait], the PC holds the answer until it has something for the emitter or the Bluetooth keyboard of this device. */
    fun hardware(session: CompanionSession, body: JSONObject, wait: Int): JSONObject =
        post(session.origin, "/api/companion/hardware", session.token, body.put("wait", wait), (wait + 8) * 1000, limit = 262_144, keep = true)

    /** With [keep], the connection stays open for the next call: a trackpad has no time for a new one at each move. */
    private fun post(origin: String, path: String, token: String?, data: JSONObject, timeout: Int = 2400, limit: Int = 16_384, keep: Boolean = false): JSONObject {
        val address = parseHttp(origin) ?: error("Invalid DashHub address")
        val connection = URL(address.resolve(path).toString()).openConnection() as HttpURLConnection
        var ended = false
        try {
            connection.requestMethod = "POST"
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 2400
            // Over Bluetooth an answer may wait behind a picture on its way.
            connection.readTimeout = if (BluetoothTunnel.leads(origin)) timeout + 6_000 else timeout
            connection.doOutput = true
            connection.useCaches = false
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setRequestProperty("Accept", "application/json")
            if (token != null) connection.setRequestProperty("Authorization", "Bearer $token")
            val payload = data.toString().toByteArray(Charsets.UTF_8)
            connection.setFixedLengthStreamingMode(payload.size)
            connection.outputStream.use { it.write(payload) }
            val status = connection.responseCode
            if (status !in 200..299) throw CompanionHttpError(status)
            val reply = connection.inputStream.reader(Charsets.UTF_8).use {
                val buffer = CharArray(limit + 1)
                var end = 0
                while (end < buffer.size) {
                    val count = it.read(buffer, end, buffer.size - end)
                    if (count < 0) break
                    end += count
                }
                check(end < buffer.size)
                String(buffer, 0, end)
            }
            ended = true
            return JSONObject(reply)
        } finally {
            if (!keep || !ended) connection.disconnect()
        }
    }
}

// Android 5 has no default network handle: the connected network of the active type stands in.
@Suppress("DEPRECATION")
private fun ConnectivityManager.defaultCapabilities() = if (Build.VERSION.SDK_INT >= 23) getNetworkCapabilities(activeNetwork)
    else activeNetworkInfo?.takeIf { it.isConnected }?.let { active -> allNetworks.firstOrNull { getNetworkInfo(it)?.type == active.type } }
        ?.let(::getNetworkCapabilities)

internal class DeviceState(private val context: Context) {
    private val audio = ContextCompat.getSystemService(context, AudioManager::class.java)
    private val batteryHealth by lazy { BatteryHealth.get(context) }
    @Suppress("DEPRECATION")
    private val appVersion = runCatching {
        context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty()
    }.getOrDefault("")

    private fun maxVolume() = audio?.getStreamMaxVolume(AudioManager.STREAM_MUSIC)?.coerceAtLeast(1) ?: 1
    private fun volume() = audio?.let {
        (it.getStreamVolume(AudioManager.STREAM_MUSIC) * 100.0 / maxVolume()).roundToInt()
    }
    private fun ringer() = when (audio?.ringerMode) {
        AudioManager.RINGER_MODE_NORMAL -> "normal"
        AudioManager.RINGER_MODE_VIBRATE -> "vibrate"
        AudioManager.RINGER_MODE_SILENT -> "silent"
        else -> null
    }

    // Before Android 6 there is no Do Not Disturb access to ask for: silent mode needs nothing.
    fun dndAllowed() = Build.VERSION.SDK_INT < 23 || ContextCompat.getSystemService(context, NotificationManager::class.java)?.isNotificationPolicyAccessGranted == true

    fun askDndAccess() = runCatching {
        context.startActivity(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }.isSuccess

    fun snapshot(): JSONObject {
        val manager = ContextCompat.getSystemService(context, ConnectivityManager::class.java)
        val capabilities = manager?.defaultCapabilities()
        val transport = when {
            capabilities == null -> "offline"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "wifi"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "ethernet"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "mobile"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN) -> "vpn"
            else -> "other"
        }
        val battery = batteryHealth.read()
        return JSONObject().apply {
            put("battery", battery.level ?: JSONObject.NULL)
            // Legacy field consumed as external power, including when a charge limit is reached.
            put("charging", battery.plugged ?: JSONObject.NULL)
            put("batteryHealth", batteryHealth.snapshot(battery))
            put("network", transport)
            put("internet", capabilities?.hasCapability(if (Build.VERSION.SDK_INT >= 23) NetworkCapabilities.NET_CAPABILITY_VALIDATED else NetworkCapabilities.NET_CAPABILITY_INTERNET) == true)
            put("ringer", ringer() ?: JSONObject.NULL)
            put("mediaVolume", volume() ?: JSONObject.NULL)
            put("diagnostics", JSONObject().apply {
                put("android", Build.VERSION.RELEASE.take(48))
                put("sdk", Build.VERSION.SDK_INT)
                if (appVersion.isNotBlank()) put("appVersion", appVersion.take(48))
                put("uptimeSeconds", SystemClock.elapsedRealtime() / 1000)
            })
        }
    }

    fun applyAudio(settings: JSONObject) {
        val manager = audio ?: return
        val mode = when (settings.optString("ringer")) {
            "normal" -> AudioManager.RINGER_MODE_NORMAL
            "vibrate" -> AudioManager.RINGER_MODE_VIBRATE
            "silent" -> AudioManager.RINGER_MODE_SILENT
            else -> null
        }
        // Entering or leaving silent toggles Do Not Disturb, which Android allows only with that access.
        if (mode != null && mode != manager.ringerMode) {
            val crossesDnd = mode == AudioManager.RINGER_MODE_SILENT || manager.ringerMode == AudioManager.RINGER_MODE_SILENT
            if (crossesDnd && !dndAllowed()) askDndAccess()
            else runCatching { manager.ringerMode = mode }
        }
        val volume = settings.optInt("mediaVolume", -1)
        if (volume in 0..100 && !manager.isVolumeFixed) {
            runCatching { manager.setStreamVolume(AudioManager.STREAM_MUSIC, (maxVolume() * volume / 100.0).roundToInt(), 0) }
        }
    }
}

internal object LiveUsbPanel {
    var url: String? = null
    @Volatile var management: CompanionSession? = null
    var ack = -1L
    val actions = ActionReceipts()

    fun clear() {
        url = null
        management = null
        ack = -1L
        actions.clear()
    }
}
