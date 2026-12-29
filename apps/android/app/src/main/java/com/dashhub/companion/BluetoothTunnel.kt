package com.dashhub.companion

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import android.util.Log
import android.webkit.CookieManager
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.io.DataInputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.locks.ReentrantLock
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import kotlin.concurrent.thread
import kotlin.concurrent.withLock

// The protocol: apps/server/dashhub/mobile/tunnel.py speaks the other side of it.

internal const val DEVICE_LINK = 'D'
internal const val TICKET_LINK = 'T'
private const val HELLO = 0
private const val OPEN = 1
internal const val DATA = 2
private const val CLOSE = 3
private const val CREDIT = 4
private const val PING = 5
private const val CHUNK = 4096
private const val WINDOW = 65536
private const val MAX_STREAMS = 60
private const val PING_MS = 4_000L
private const val SILENCE_MS = 12_000L
private const val LOCAL_PORT = 47616

internal class TunnelRefused : IOException("The PC does not know this device")

internal fun derive(key: ByteArray, label: String, transcript: ByteArray): ByteArray =
    Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key, "HmacSHA256")) }.doFinal(label.toByteArray() + transcript)

internal fun frame(kind: Int, stream: Int, body: ByteArray = ByteArray(0)): ByteArray =
    ByteBuffer.allocate(3 + body.size).put(kind.toByte()).putShort(stream.toShort()).put(body).array()

internal class Sealer(key: ByteArray) {
    private val key = SecretKeySpec(key, "AES")
    private var count = 0L

    private fun run(mode: Int, data: ByteArray): ByteArray = Cipher.getInstance("AES/GCM/NoPadding").run {
        init(mode, key, GCMParameterSpec(128, ByteBuffer.allocate(12).putInt(0).putLong(++count).array()))
        doFinal(data)
    }

    fun seal(frame: ByteArray): ByteArray = run(Cipher.ENCRYPT_MODE, frame).let { ByteBuffer.allocate(2 + it.size).putShort(it.size.toShort()).put(it).array() }
    fun open(record: ByteArray): ByteArray = run(Cipher.DECRYPT_MODE, record)
}

/** A port of this device that leads to the PC: each connection made to it travels, encrypted, in one Bluetooth link. */
internal class TunnelLink(input: InputStream, private val output: OutputStream, kind: Char, who: String, key: ByteArray,
                          port: Int = LOCAL_PORT, private val hangUp: () -> Unit) {
    private class Stream(val id: Int, val socket: Socket) {
        val inbox = LinkedBlockingQueue<ByteArray>()
        val room = Semaphore(WINDOW)
    }

    private val input = DataInputStream(input)
    private val sealer: Sealer
    private val opener: Sealer
    private val streams = ConcurrentHashMap<Int, Stream>()
    // Fair: a big file and a tap on a button take turns.
    private val turn = ReentrantLock(true)
    private val closed = AtomicBoolean(false)
    private val ended = CountDownLatch(1)
    private val server: ServerSocket
    @Volatile private var heard = System.nanoTime()
    private var last = 0
    val secret = newNonce()
    val authority: String
    val open get() = !closed.get()

    init {
        val name = who.toByteArray()
        val head = "DHB1$kind".toByteArray() + name.size.toByte() + name
        val nonce = ByteArray(16).also(SecureRandom()::nextBytes)
        output.write(head + nonce)
        output.flush()
        if (this.input.readByte().toInt() != 1) throw TunnelRefused()
        val transcript = head + nonce + ByteArray(16).also(this.input::readFully)
        // The PC proves itself first, so nothing that takes its place learns anything.
        if (!MessageDigest.isEqual(ByteArray(32).also(this.input::readFully), derive(key, "pc", transcript))) throw TunnelRefused()
        output.write(derive(key, "phone", transcript))
        output.flush()
        sealer = Sealer(derive(key, "key phone", transcript))
        opener = Sealer(derive(key, "key pc", transcript))
        val here = InetAddress.getByName("127.0.0.1")
        server = runCatching { ServerSocket(port, 50, here) }.getOrElse { ServerSocket(0, 50, here) }
        authority = "127.0.0.1:${server.localPort}"
        try {
            send(HELLO, 0, JSONObject().put("authority", authority).put("secret", secret).toString().toByteArray())
        } catch (e: Exception) {
            server.close()
            throw e
        }
        thread(name = "tunnel-read", isDaemon = true) { ending { while (open) receive() } }
        thread(name = "tunnel-accept", isDaemon = true) { ending { while (open) accept(server.accept()) } }
    }

    private fun ending(work: () -> Unit) {
        try { work() } catch (_: Exception) { } finally { close() }
    }

    fun quietFor() = (System.nanoTime() - heard) / 1_000_000

    /** Waits, but no longer than the link lasts. */
    fun rest(ms: Long) = ended.await(ms, TimeUnit.MILLISECONDS)

    fun ping() = runCatching { send(PING, 0) }

    private fun send(kind: Int, stream: Int, body: ByteArray = ByteArray(0)) = turn.withLock {
        if (closed.get()) throw IOException("closed")
        output.write(sealer.seal(frame(kind, stream, body)))
        output.flush()
    }

    private fun receive() {
        val record = ByteArray(input.readUnsignedShort()).also(input::readFully)
        val data = ByteBuffer.wrap(opener.open(record))
        heard = System.nanoTime()
        val kind = data.get().toInt()
        val stream = streams[data.short.toInt() and 0xffff] ?: return
        when (kind) {
            DATA -> stream.inbox.put(ByteArray(data.remaining()).also(data::get))
            CREDIT -> stream.room.release(data.int)
            CLOSE -> stream.inbox.put(ByteArray(0))
        }
    }

    private fun accept(socket: Socket) {
        if (streams.size >= MAX_STREAMS) return socket.close()
        do last = last % 65535 + 1 while (streams.containsKey(last))
        val stream = Stream(last, socket)
        socket.tcpNoDelay = true
        streams[stream.id] = stream
        send(OPEN, stream.id)
        thread(name = "tunnel-up", isDaemon = true) { finishing(stream) { up(stream) } }
        thread(name = "tunnel-down", isDaemon = true) { finishing(stream) { down(stream) } }
    }

    private fun up(stream: Stream) {
        val buffer = ByteArray(CHUNK)
        while (true) {
            val size = stream.socket.getInputStream().read(buffer)
            if (size < 0) return
            stream.room.acquire(size)
            if (streams[stream.id] !== stream) return
            send(DATA, stream.id, buffer.copyOf(size))
        }
    }

    private fun down(stream: Stream) {
        while (true) {
            val data = stream.inbox.take()
            if (data.isEmpty()) return
            stream.socket.getOutputStream().write(data)
            send(CREDIT, stream.id, ByteBuffer.allocate(4).putInt(data.size).array())
        }
    }

    private fun finishing(stream: Stream, work: () -> Unit) {
        try { work() } catch (_: Exception) { } finally {
            if (streams.remove(stream.id, stream)) runCatching { send(CLOSE, stream.id) }
            release(stream)
        }
    }

    private fun release(stream: Stream) {
        runCatching { stream.socket.close() }
        stream.inbox.put(ByteArray(0))
        stream.room.release(CHUNK)
    }

    fun close() {
        if (!closed.compareAndSet(false, true)) return
        runCatching { server.close() }
        runCatching { hangUp() }
        ended.countDown()
        streams.values.forEach(::release)
        streams.clear()
    }
}

// The Bluetooth of this device

/** Leads to the paired PC over Bluetooth while the network does not. */
internal object BluetoothTunnel {
    private val SERVICE = UUID.fromString("d45b0001-6f0e-4c1b-9a53-1c7f0a9e2d10")
    private const val RETRY_MS = 15_000L
    private const val RECENT_MS = 300_000L
    private const val REFUSED_MS = 60_000L
    private const val DIRECT_MS = 30_000L
    private const val UNUSED_MS = 90_000L

    @Volatile private var link: TunnelLink? = null
    // The pairing the link was opened with: with another PC, it leads nowhere.
    @Volatile private var owner = ""
    @Volatile private var used = 0L
    private val busy = AtomicBoolean(false)
    @Volatile private var next = 0L
    // Closed on purpose since: a link still being opened is not wanted any more.
    @Volatile private var round = 0
    @Volatile private var ready: () -> Unit = {}
    @Volatile private var lost = -RECENT_MS
    @Volatile private var failures = 0
    private var direct = 0L

    /** The address that leads to the PC, while the link is up. Asking for it keeps the link: with nobody asking, it closes. */
    fun origin(session: CompanionSession?): String? {
        val open = link?.takeIf { it.open && session != null && owner == sha256(session.token) } ?: return null
        used = SystemClock.elapsedRealtime()
        return "http://${open.authority}/"
    }
    val cookie: String? get() = link?.let { "$COOKIE=${it.secret}" }

    fun leads(address: String) = link?.let { it.open && parseHttp(address)?.rawAuthority == it.authority } == true

    fun through(session: CompanionSession) = origin(session)?.let { session.copy(origin = it) } ?: session

    /** With the link up, the network is only tried again now and then: each try takes two seconds when it leads nowhere. */
    fun directDue(): Boolean {
        val now = SystemClock.elapsedRealtime()
        if (now - direct < DIRECT_MS) return false
        direct = now
        return true
    }

    /** Bluetooth is on and still leads nowhere, several times in a row. */
    val stuck get() = failures >= 3

    private fun adapter(context: Context) = ContextCompat.getSystemService(context, BluetoothManager::class.java)?.adapter

    fun permission() = if (Build.VERSION.SDK_INT >= 31) Manifest.permission.BLUETOOTH_CONNECT else null

    /** What stops Bluetooth on this device: "none", "permission", "off", or nothing. */
    fun missing(context: Context): String {
        val adapter = adapter(context) ?: return "none"
        permission()?.let { if (ContextCompat.checkSelfPermission(context, it) != PackageManager.PERMISSION_GRANTED) return "permission" }
        return if (runCatching { adapter.isEnabled }.getOrDefault(false)) "" else "off"
    }

    @SuppressLint("MissingPermission")
    private fun dial(context: Context, pc: String, kind: Char, who: String, key: ByteArray): TunnelLink {
        val device = checkNotNull(adapter(context)).getRemoteDevice(pc)
        // No pairing of the two devices to accept in Android and on the PC: the tunnel checks both ends and encrypts by itself.
        val socket = device.createInsecureRfcommSocketToServiceRecord(SERVICE)
        try {
            socket.connect()
            // A program that holds the radio without answering must not keep this thread.
            val guard = thread(name = "tunnel-guard", isDaemon = true) {
                try { Thread.sleep(10_000); socket.close() } catch (_: InterruptedException) { }
            }
            try {
                return TunnelLink(socket.inputStream, socket.outputStream, kind, who, key) {
                    lost = SystemClock.elapsedRealtime()
                    socket.close()
                }
            } finally {
                guard.interrupt()
            }
        } catch (e: Exception) {
            runCatching { socket.close() }
            throw e
        }
    }

    /** Opens the link on its own thread, now and then at most, and says when it is up. */
    fun connect(context: Context, session: CompanionSession, up: (() -> Unit)? = null) {
        if (up != null) ready = up
        val app = context.applicationContext
        val pc = PanelPreferences(app).bluetoothPc() ?: return
        val key = sha256(session.token)
        if (link?.open == true && owner != key) close()
        if (link?.open == true || missing(app).isNotEmpty() || SystemClock.elapsedRealtime() < next || !busy.compareAndSet(false, true)) return
        val asked = round
        thread(name = "bluetooth-tunnel") {
            var pause = RETRY_MS
            try {
                val made = dial(app, pc, DEVICE_LINK, session.id, key.toByteArray())
                try {
                    // Paired with another PC, or told not to use Bluetooth, while the radio was connecting.
                    val now = PanelPreferences(app)
                    if (asked != round || now.bluetoothPc() != pc || now.session()?.token != session.token) throw IOException("not wanted any more")
                    // The page has to carry this secret: other apps of this device can reach the port too.
                    CookieManager.getInstance().setCookie("http://127.0.0.1", "$COOKIE=${made.secret}; Path=/; HttpOnly; SameSite=Strict")
                } catch (e: Exception) {
                    made.close()
                    throw e
                }
                owner = key
                link = made
                used = SystemClock.elapsedRealtime()
                direct = used
                pause = 0
                failures = 0
                Log.i(COMPANION_LOG, "Bluetooth link up")
                thread(name = "tunnel-watch", isDaemon = true) { watch(app, session, made) }
                ready()
            } catch (e: TunnelRefused) {
                pause = REFUSED_MS
                Log.i(COMPANION_LOG, "Bluetooth link refused")
            } catch (e: Exception) {
                // Just after a link, DashHub or the PC restarts: nothing is wrong yet.
                if (SystemClock.elapsedRealtime() - lost >= RECENT_MS) failures++
                Log.i(COMPANION_LOG, "Bluetooth link unavailable: ${e.javaClass.simpleName}")
            } finally {
                next = SystemClock.elapsedRealtime() + pause
                busy.set(false)
            }
        }
    }

    private fun watch(app: Context, session: CompanionSession, made: TunnelLink) {
        while (!made.rest(PING_MS)) {
            if (SystemClock.elapsedRealtime() - used > UNUSED_MS) return close()
            if (made.quietFor() > SILENCE_MS) made.close() else made.ping()
        }
        Log.i(COMPANION_LOG, "Bluetooth link lost")
        // It fell by itself: DashHub restarts, or Bluetooth was turned off. Nobody has to notice before it is tried again.
        while (link === made) {
            val since = SystemClock.elapsedRealtime() - lost
            if (since > RECENT_MS) return
            next = 0
            connect(app, session)
            Thread.sleep(if (since < 30_000) 1_500 else 5_000)
        }
    }

    /** Blocks. The first pairing, for a phone that never reached this PC any other way. */
    fun pair(context: Context, target: PairingLink, previous: String?): CompanionSession {
        close()
        val guest = dial(context.applicationContext, checkNotNull(target.bluetooth), TICKET_LINK, "", target.ticket.toByteArray())
        try {
            next = 0
            return CompanionClient.pair(target.copy(origin = "http://${guest.authority}/"), previous).copy(origin = target.origin)
        } finally {
            guest.close()
        }
    }

    fun close() {
        round++
        link?.close()
        link = null
    }

    private const val COOKIE = "dashhub_bluetooth"
}
