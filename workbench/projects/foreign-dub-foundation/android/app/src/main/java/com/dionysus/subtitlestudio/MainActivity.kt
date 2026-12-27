package com.dionysus.subtitlestudio

import android.annotation.SuppressLint
import android.os.Bundle
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.appcompat.app.AppCompatActivity

/**
 * B15 Android shell — WebView over the existing Subtitle Studio web UI.
 *
 * Default URL: http://10.0.2.2:8765  (emulator → host machine loopback)
 * On a real phone, set the PC LAN IP, e.g. http://192.168.1.20:8765
 * (run `python3 run_web.py --host 0.0.0.0 --port 8765` on the PC first).
 *
 * Offline fallback: copy prototype offline HTML into app/src/main/assets/index.html
 * and load "file:///android_asset/index.html" when the server is unreachable.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        webView = WebView(this)
        setContentView(webView)

        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        webView.settings.mediaPlaybackRequiresUserGesture = false
        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?,
            ): Boolean = false // stay inside WebView for same host navigations
        }
        // Without any WebChromeClient, window.prompt() in the web UI returns
        // null and the API token can never be entered — which makes the LAN
        // workflow documented in README.md fail with 401s on every API call.
        webView.webChromeClient = WebChromeClient()

        // The activity is exported (it is the launcher), so any app can start
        // it with an arbitrary url extra. Accept only absolute http(s) URLs;
        // anything else falls back to the configured server.
        val requested = intent.getStringExtra(EXTRA_URL)
        val url = if (isValidHttpUrl(requested)) requested!! else getString(R.string.default_server_url)
        webView.loadUrl(url)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (webView.canGoBack()) webView.goBack() else super.onBackPressed()
    }

    private fun isValidHttpUrl(value: String?): Boolean {
        if (value.isNullOrBlank()) return false
        return try {
            val uri = java.net.URI(value)
            (uri.scheme.equals("http", ignoreCase = true) || uri.scheme.equals("https", ignoreCase = true)) &&
                !uri.host.isNullOrBlank() &&
                uri.rawUserInfo == null
        } catch (_: Exception) {
            false
        }
    }

    companion object {
        const val EXTRA_URL = "url"
    }
}
