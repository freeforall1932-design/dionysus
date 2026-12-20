package org.example.saucenao

import com.wireguard.android.backend.Tunnel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EmbeddedVpnTest {
    @Test fun reportsTunnelEventsAndRemovesListeners() {
        var notifications = 0
        val listener: () -> Unit = { notifications++ }
        EmbeddedVpn.addListener(listener)
        try {
            EmbeddedVpn.reportState(Tunnel.State.UP)
            assertTrue(EmbeddedVpn.isUp())
            assertTrue(EmbeddedVpn.status().contains("not verified"))
            EmbeddedVpn.reportState(Tunnel.State.DOWN)
            assertFalse(EmbeddedVpn.isUp())
            assertEquals(2, notifications)
            EmbeddedVpn.removeListener(listener)
            EmbeddedVpn.reportState(Tunnel.State.DOWN)
            assertEquals(2, notifications)
        } finally {
            EmbeddedVpn.removeListener(listener)
            EmbeddedVpn.reportState(Tunnel.State.DOWN)
        }
    }
}
