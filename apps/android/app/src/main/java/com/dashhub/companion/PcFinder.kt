package com.dashhub.companion

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.SystemClock
import androidx.core.content.ContextCompat
import java.net.Inet4Address
import java.net.InetAddress
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

private const val SERVICE = "_dashhub._tcp."
private const val SEARCH_MS = 6_000L
private const val RESOLVE_MS = 3_000L
private const val PAUSE_MS = 60_000L
private const val MAX_TRIED = 16

/** Looks for the paired PC on the local network once its saved address stops answering. */
internal object PcFinder {
    private val last = AtomicLong(-PAUSE_MS)

    /** Blocks for a few seconds, at most once a minute. The new address, null when no machine proves it is the paired PC. */
    fun find(context: Context, session: CompanionSession): String? {
        if (!followable(session.origin)) return null
        val now = SystemClock.elapsedRealtime()
        val before = last.get()
        if (now - before < PAUSE_MS || !last.compareAndSet(before, now)) return null
        val nsd = ContextCompat.getSystemService(context.applicationContext, NsdManager::class.java) ?: return null
        val found = LinkedBlockingQueue<NsdServiceInfo>()
        val listener = object : NsdManager.DiscoveryListener {
            override fun onServiceFound(info: NsdServiceInfo) { found.offer(info) }
            override fun onServiceLost(info: NsdServiceInfo) = Unit
            override fun onDiscoveryStarted(type: String) = Unit
            override fun onDiscoveryStopped(type: String) = Unit
            override fun onStartDiscoveryFailed(type: String, error: Int) = Unit
            override fun onStopDiscoveryFailed(type: String, error: Int) = Unit
        }
        if (runCatching { nsd.discoverServices(SERVICE, NsdManager.PROTOCOL_DNS_SD, listener) }.isFailure) return null
        try {
            val tried = mutableSetOf(session.origin)
            while (true) {
                val left = now + SEARCH_MS - SystemClock.elapsedRealtime()
                if (left <= 0) return null
                val service = found.poll(left, TimeUnit.MILLISECONDS)?.let { resolve(nsd, it) } ?: continue
                val listed = service.attributes["ip"]?.toString(Charsets.US_ASCII)
                for (origin in advertisedOrigins(listed, hostOf(service), service.port)) {
                    if (tried.size > MAX_TRIED) return null
                    if (tried.add(origin) && CompanionClient.proves(origin, session)) return origin
                }
            }
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            return null
        } finally {
            runCatching { nsd.stopServiceDiscovery(listener) }
        }
    }

    @Suppress("DEPRECATION")
    private fun hostOf(service: NsdServiceInfo) = (service.host as? Inet4Address)?.hostAddress

    // Older Android versions resolve one service at a time.
    @Suppress("DEPRECATION")
    private fun resolve(nsd: NsdManager, info: NsdServiceInfo): NsdServiceInfo? {
        val done = CountDownLatch(1)
        var resolved: NsdServiceInfo? = null
        runCatching {
            nsd.resolveService(info, object : NsdManager.ResolveListener {
                override fun onServiceResolved(service: NsdServiceInfo) { resolved = service; done.countDown() }
                override fun onResolveFailed(service: NsdServiceInfo, error: Int) = done.countDown()
            })
        }.onFailure { return null }
        done.await(RESOLVE_MS, TimeUnit.MILLISECONDS)
        return resolved
    }
}

private val IPV4 = Regex("(?:(?:25[0-5]|2[0-4]\\d|1?\\d?\\d)(?:\\.|$)){4}")

private fun localAddress(value: String): Boolean {
    if (!IPV4.matches(value) || value.endsWith(".")) return false
    val address = InetAddress.getByName(value)
    val bytes = address.address.map { it.toInt() and 0xff }
    return !address.isLoopbackAddress && (address.isSiteLocalAddress || (bytes[0] == 100 && bytes[1] in 64..127))
}

/** A PC saved by name is looked up by name, and an HTTPS address is tied to its certificate: only a plain IP address is replaced. */
internal fun followable(origin: String): Boolean {
    val uri = parseHttp(origin) ?: return false
    return uri.scheme == "http" && localAddress(uri.host)
}

/** The addresses a service gives, kept only when they are plain ones of a local network. */
internal fun advertisedOrigins(listed: String?, host: String?, port: Int): List<String> {
    if (port !in 1..65535) return emptyList()
    return (listed.orEmpty().split(',').take(8) + listOfNotNull(host)).map { it.trim() }.filter(::localAddress).distinct()
        .map { "http://$it:$port/" }
}

internal fun newNonce(): String = ByteArray(20).also(SecureRandom()::nextBytes).joinToString("") { "%02x".format(it) }

private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }

internal fun sha256(value: String) = hex(MessageDigest.getInstance("SHA-256").digest(value.toByteArray()))

internal fun proofMatches(proof: String, token: String, nonce: String, authority: String): Boolean {
    // The PC keeps the digest of the token, not the token: that digest is the key both sides share.
    val key = sha256(token)
    val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key.toByteArray(), "HmacSHA256")) }
    val expected = hex(mac.doFinal("dashhub-find|$nonce|${authority.lowercase(java.util.Locale.ROOT)}".toByteArray()))
    return MessageDigest.isEqual(expected.toByteArray(), proof.toByteArray())
}
