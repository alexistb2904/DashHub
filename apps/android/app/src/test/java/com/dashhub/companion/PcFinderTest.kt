package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class PcFinderTest {
    @Test
    fun keepsOnlyLocalAddresses() {
        assertEquals(listOf("http://192.168.1.9:47615/", "http://100.90.1.2:47615/", "http://10.0.0.5:47615/"),
            advertisedOrigins("192.168.1.9, 8.8.8.8,127.0.0.1,evil.example,100.90.1.2,300.1.1.1,192.168.1", "10.0.0.5", 47615))
        assertEquals(listOf("http://192.168.1.9:80/"), advertisedOrigins(null, "192.168.1.9", 80))
        assertEquals(emptyList<String>(), advertisedOrigins("192.168.1.9", null, 0))
    }

    @Test
    fun onlyReplacesPlainAddresses() {
        assertTrue(followable("http://192.168.1.55:8765/"))
        listOf("https://192.168.1.55/", "http://my-pc.lan:8765/", "http://8.8.8.8/", "nothing").forEach { assertFalse(it, followable(it)) }
    }

    // The same values are checked against the PC's code in apps/server/tests/displays/test_known_devices.py.
    @Test
    fun acceptsOnlyTheProofOfThePairedPc() {
        val token = "t".repeat(43)
        val nonce = "0123456789abcdef0123456789abcdef01234567"
        val proof = "91cc3e6fcd4410b71615885e6d26cbdd1e12ddbd770f11f0973bd65c764304ae"
        assertTrue(proofMatches(proof, token, nonce, "192.168.1.9:47615"))
        assertFalse(proofMatches(proof, token, nonce, "192.168.1.66:47615"))
        assertFalse(proofMatches(proof, token, newNonce(), "192.168.1.9:47615"))
        assertFalse(proofMatches(proof, "u".repeat(43), nonce, "192.168.1.9:47615"))
        assertFalse(proofMatches("", token, nonce, "192.168.1.9:47615"))
        assertTrue(newNonce().matches(Regex("[A-Za-z0-9_-]{32,64}")))
    }
}
