package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class ChargeControlTest {
    @Test fun onlyPrivateLiteralAddresses() {
        assertEquals("192.168.1.40", privatePlugAddress("192.168.1.40"))
        assertEquals("10.0.0.2", privatePlugAddress("10.0.0.2"))
        assertEquals("172.31.1.1", privatePlugAddress("172.31.1.1"))
        for (invalid in listOf("127.0.0.1", "8.8.8.8", "169.254.1.2", "172.32.0.1",
            "192.168.1.255", "192.168.1.4:80", "http://192.168.1.2", "localhost", "192.168.0.999"))
            assertNull(invalid, privatePlugAddress(invalid))
    }
    @Test fun chargeWindowHasReserveAndHysteresis() {
        assertTrue(validChargeWindow(40, 70))
        assertTrue(validChargeWindow(50, 80))
        assertFalse(validChargeWindow(20, 70))
        assertFalse(validChargeWindow(50, 60))
        assertFalse(validChargeWindow(40, 95))
    }
}
