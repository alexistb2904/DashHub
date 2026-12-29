package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test
import java.io.DataInputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.URI
import java.nio.ByteBuffer
import java.security.SecureRandom
import kotlin.concurrent.thread

class BluetoothTunnelTest {
    private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }

    @Test
    fun agreesWithThePcOnKeysAndRecords() {
        // The same numbers as test_vectors in apps/server/tests/mobile/test_direct.py.
        val transcript = "DHB1D".toByteArray() + 3 + "abc".toByteArray() + ByteArray(32) { it.toByte() }
        val key = derive("secret".toByteArray(), "key phone", transcript)
        assertEquals("8812d3fbd0387ae4f86433b73a893b1cd9233a24bad78739aa61e6c825df7e32", hex(key))
        assertEquals("0018b57d6c5c34e91c5589ee97b85f57fc2eab984e24bd7c6e95", hex(Sealer(key).seal(frame(DATA, 7, "hello".toByteArray()))))
    }

    @Test
    fun readsTheCodeOfABluetoothPairing() {
        val token = "z".repeat(32)
        assertEquals(PairingLink("http://192.168.1.5:47615/", token, "AA:BB:CC:00:11:22"),
            pairingLink("http://192.168.1.5:47615/?companion_pair=$token&bt=AABBCC001122"))
        listOf("bt=AABBCC00112", "bt=aabbcc001122", "bt=AABBCC001122&x=1", "bt=", "tb=AABBCC001122").forEach {
            assertNull(it, pairingLink("http://192.168.1.5:47615/?companion_pair=$token&$it"))
        }
    }

    /** A PC that sends every byte back, and [honest] or not about knowing the secret. */
    private fun echoPc(socket: Socket, key: ByteArray, honest: Boolean = true) = thread(isDaemon = true) {
        runCatching {
            val input = DataInputStream(socket.getInputStream())
            val output = socket.getOutputStream()
            val head = ByteArray(6).also(input::readFully)
            val rest = ByteArray(head[5] + 16).also(input::readFully)
            val nonce = ByteArray(16).also(SecureRandom()::nextBytes)
            val transcript = head + rest + nonce
            output.write(byteArrayOf(1) + nonce + derive(if (honest) key else "wrong".toByteArray(), "pc", transcript))
            assertArrayEquals(derive(key, "phone", transcript), ByteArray(32).also(input::readFully))
            val opener = Sealer(derive(key, "key phone", transcript))
            val sealer = Sealer(derive(key, "key pc", transcript))
            while (true) {
                val data = ByteBuffer.wrap(opener.open(ByteArray(input.readUnsignedShort()).also(input::readFully)))
                val kind = data.get().toInt()
                val stream = data.short.toInt()
                val body = ByteArray(data.remaining()).also(data::get)
                if (kind != DATA) continue
                output.write(sealer.seal(frame(4, stream, ByteBuffer.allocate(4).putInt(body.size).array())))
                output.write(sealer.seal(frame(DATA, stream, body)))
            }
        }
    }

    private fun link(honest: Boolean = true): TunnelLink {
        val key = "a secret both sides know".toByteArray()
        return ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use { door ->
            val phone = Socket("127.0.0.1", door.localPort)
            echoPc(door.accept(), key, honest)
            TunnelLink(phone.getInputStream(), phone.getOutputStream(), DEVICE_LINK, "abc", key, port = 0) { phone.close() }
        }
    }

    @Test
    fun carriesSeveralConnectionsAtOnce() {
        val link = link()
        val port = URI("http://${link.authority}/").port
        val results = List(5) { n ->
            val sent = ByteArray(300_000).also(SecureRandom()::nextBytes)
            var back = ByteArray(0)
            thread {
                Socket("127.0.0.1", port).use { socket ->
                    thread(isDaemon = true) { runCatching { socket.getOutputStream().write(sent) } }
                    back = ByteArray(sent.size).also(DataInputStream(socket.getInputStream())::readFully)
                }
            } to { assertArrayEquals("connection $n", sent, back) }
        }
        results.forEach { (worker, check) -> worker.join(20_000); check() }
        assertTrue(link.open)
        link.close()
        assertFalse(link.open)
        // The port answers until the thread that waits on it has left.
        val refused = (1..100).any { runCatching { Socket("127.0.0.1", port).close() }.isFailure || run { Thread.sleep(20); false } }
        assertTrue("the port still answers", refused)
    }

    @Test
    fun leavesAPcThatDoesNotKnowTheSecret() {
        assertThrows(TunnelRefused::class.java) { link(honest = false) }
    }
}
