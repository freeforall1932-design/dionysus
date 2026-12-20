package org.example.saucenao

import android.content.Context
import android.net.Uri
import com.wireguard.android.backend.GoBackend
import com.wireguard.android.backend.Tunnel
import com.wireguard.config.Config
import java.io.ByteArrayInputStream
import java.util.concurrent.Executors
import java.util.concurrent.CopyOnWriteArraySet

/** In-memory only: no VPN profile, private key, or Proton credentials are persisted. */
internal object EmbeddedVpn {
    private const val MAX_CONFIG_BYTES = 64 * 1024
    private val executor = Executors.newSingleThreadExecutor()
    @Volatile private var config: Config? = null
    @Volatile private var up = false
    @Volatile private var busy = false
    @Volatile private var message = "VPN not started. Import a Proton WireGuard configuration."
    private var backend: GoBackend? = null
    private val listeners = CopyOnWriteArraySet<() -> Unit>()
    fun addListener(listener: () -> Unit) { listeners.add(listener) }
    fun removeListener(listener: () -> Unit) { listeners.remove(listener) }
    private fun notifyListeners() { listeners.forEach { it() } }
    private val tunnel = object : Tunnel {
        override fun getName() = "image-search"
        override fun onStateChange(newState: Tunnel.State) { reportState(newState) }
    }

    internal fun reportState(newState: Tunnel.State) {
        up = newState == Tunnel.State.UP
        message = if (up) "VPN tunnel started; connectivity and routing are not verified."
        else "VPN tunnel stopped. Traffic may use the normal connection."
        notifyListeners()
    }

    fun hasConfig() = config != null
    fun isUp() = up
    fun isBusy() = busy
    fun status() = message

    @Synchronized
    fun loadConfig(context: Context, uri: Uri, done: (String) -> Unit) {
        if (busy || up) { done("Disconnect the VPN before changing its configuration."); return }
        busy = true
        executor.execute {
            val result = try {
                val bytes = context.contentResolver.openInputStream(uri)?.use { input ->
                    val output = java.io.ByteArrayOutputStream()
                    val buffer = ByteArray(4096)
                    while (true) {
                        val n = input.read(buffer)
                        if (n < 0) break
                        if (output.size() + n > MAX_CONFIG_BYTES) error("Configuration too large")
                        output.write(buffer, 0, n)
                    }
                    output.toByteArray()
                } ?: error("Cannot open configuration")
                config = Config.parse(ByteArrayInputStream(bytes))
                bytes.fill(0)
                "Configuration loaded in memory. Tap Connect VPN."
            } catch (_: Exception) {
                config = null
                "Could not read the WireGuard configuration. Select a valid Proton .conf file."
            }
            message = result
            busy = false
            notifyListeners()
            done(result)
        }
    }

    @Synchronized
    fun connect(context: Context, done: (String) -> Unit) {
        if (busy) { done("VPN operation already in progress."); return }
        busy = true
        executor.execute {
            val result = try {
                val profile = config ?: error("No configuration")
                val engine = backend ?: GoBackend(context.applicationContext).also { backend = it }
                engine.setState(tunnel, Tunnel.State.UP, profile)
                "VPN tunnel started; connectivity and routing are not verified."
            } catch (_: Exception) {
                "VPN could not start. Check the configuration, network and Android VPN permission."
            }
            message = result
            busy = false
            notifyListeners()
            done(result)
        }
    }

    @Synchronized
    fun disconnect(context: Context, done: (String) -> Unit) {
        if (busy) { done("VPN operation already in progress."); return }
        busy = true
        executor.execute {
            val result = try {
                val engine = backend ?: GoBackend(context.applicationContext).also { backend = it }
                engine.setState(tunnel, Tunnel.State.DOWN, null)
                "VPN stopped. Traffic may use the normal connection."
            } catch (_: Exception) {
                "Could not stop VPN. Check Android VPN settings."
            }
            message = result
            busy = false
            notifyListeners()
            done(result)
        }
    }
}
