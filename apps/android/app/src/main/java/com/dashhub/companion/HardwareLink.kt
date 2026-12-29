package com.dashhub.companion

import android.content.Context
import android.hardware.ConsumerIrManager
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executors
import kotlin.concurrent.thread

internal object Infrared {
    private fun emitter(context: Context) = ContextCompat.getSystemService(context, ConsumerIrManager::class.java)

    fun available(context: Context) = runCatching { emitter(context)?.hasIrEmitter() == true }.getOrDefault(false)

    fun send(context: Context, frequency: Int, pulses: IntArray) {
        require(validSignal(frequency, pulses)) { "Invalid signal" }
        val emitter = checkNotNull(emitter(context)) { "No emitter" }
        emitter.transmit(frequency, pulses)
    }
}

/** Android refuses signals of two seconds or more, and an emitter only knows a few kHz around the usual 38. */
internal fun validSignal(frequency: Int, pulses: IntArray) =
    frequency in 10_000..500_000 && pulses.size in 2..1_024 && pulses.all { it in 1..500_000 } && pulses.sumOf(Int::toLong) < 2_000_000

/** Does for the paired DashHub what needs this device's own hardware, while the app is open or its Bluetooth keyboard is on. */
internal object HardwareLink {
    private val holders = mutableSetOf<Any>()
    private val done = ConcurrentLinkedQueue<JSONObject>()
    private val aside = Executors.newSingleThreadExecutor()
    @Volatile private var loop: Thread? = null

    @Synchronized
    fun hold(context: Context, who: Any) {
        // With neither an emitter nor the keyboard there is nothing to offer, so nothing is asked.
        if (who !is InputService && !Infrared.available(context)) return
        holders += who
        if (loop != null) return
        val app = context.applicationContext
        loop = thread(name = "hardware-link") { runCatching { run(app) } }
    }

    @Synchronized
    fun release(context: Context, who: Any) {
        if (!holders.remove(who) || holders.isNotEmpty()) return
        loop?.interrupt()
        loop = null
        val app = context.applicationContext
        aside.execute { runCatching { session(app)?.let { CompanionClient.hardware(it, JSONObject().put("bye", true), 0) } } }
    }

    /** The keyboard connected, or lost its device: DashHub learns it now instead of at the next request. */
    fun poke(context: Context) {
        if (loop == null) return
        val app = context.applicationContext
        aside.execute { runCatching { session(app)?.let { exchange(app, it, 0) } } }
    }

    private fun session(context: Context) = LiveUsbPanel.management ?: PanelPreferences(context).session()?.let(BluetoothTunnel::through)

    private fun run(context: Context) {
        var failures = 0
        while (loop === Thread.currentThread()) {
            val session = session(context)
            val result = if (session == null) null else runCatching { exchange(context, session, 20) }
            if (result?.isSuccess == true) {
                failures = 0
                continue
            }
            // A button held for a drag must not stay down because the network went away.
            if (failures++ == 0 && session != null) BluetoothKeyboard.release()
            val status = (result?.exceptionOrNull() as? CompanionHttpError)?.status
            if (session != null && status == null && failures % 12 == 3)
                PcFinder.find(context, session)?.let { PanelPreferences(context).move(session, it) }
            Thread.sleep(when (status) {
                // A DashHub from before this feature, or a pairing that ended.
                404, 401, 410 -> 60_000L
                null -> if (failures == 1 && session != null) 100L else 5_000L
                else -> 5_000L
            })
        }
    }

    private fun exchange(context: Context, session: CompanionSession, wait: Int) {
        val said = generateSequence { done.poll() }.toList()
        val reply = try {
            CompanionClient.hardware(session, JSONObject().put("ir", Infrared.available(context)).put("hid", BluetoothKeyboard.status.json()).put("done", JSONArray(said)), wait)
        } catch (e: Exception) {
            done += said
            throw e
        }
        val commands = reply.optJSONArray("commands") ?: return
        for (index in 0 until commands.length()) commands.optJSONObject(index)?.let { perform(context, it) }
    }

    private fun perform(context: Context, command: JSONObject) {
        when (command.optString("do")) {
            "ir" -> {
                val result = runCatching {
                    val pulses = command.getJSONArray("pulses")
                    Infrared.send(context, command.getInt("freq"), IntArray(pulses.length()) { pulses.getInt(it) })
                }
                done += JSONObject().put("id", command.optInt("id")).put("error", result.exceptionOrNull()?.let { it.message ?: "Infrared failed" }.orEmpty())
            }
            "keys" -> BluetoothKeyboard.keys(command.optString("keys"))
            "text" -> BluetoothKeyboard.type(command.optString("text"))
            "media" -> BluetoothKeyboard.media(command.optString("key"))
            "click" -> BluetoothKeyboard.click(command.optString("button", "left"), command.optString("hold", "click"))
            "scroll" -> BluetoothKeyboard.scroll(command.optInt("x").toFloat(), command.optInt("y").toFloat())
            "move" -> BluetoothKeyboard.move(command.optInt("x").toFloat(), command.optInt("y").toFloat())
            "connect" -> BluetoothKeyboard.connect(command.optString("host"))
        }
    }
}
