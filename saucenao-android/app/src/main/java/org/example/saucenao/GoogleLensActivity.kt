package org.example.saucenao

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

/** Displays Google's own page, not an extracted or merged result list. */
class GoogleLensActivity : Activity() {
    private var webView: WebView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val url = intent.getStringExtra(EXTRA_URL)?.let(GoogleLensClient::safeResultUrl)
        if (url == null) { finish(); return }
        val layout = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        layout.addView(TextView(this).apply {
            text = "Google Lens results · Google may load additional content. External links open in your browser."
            setPadding(16, 16, 16, 16)
        })
        val settingsButton = Button(this).apply { text = "Google SafeSearch settings" }
        layout.addView(settingsButton)
        val browser = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val target = request.url.toString()
                    if (GoogleLensClient.safeResultUrl(target) != null) return false
                    if (request.isForMainFrame && request.hasGesture() &&
                        (request.url.scheme.equals("https", true) || request.url.scheme.equals("http", true))) {
                        try { startActivity(Intent(Intent.ACTION_VIEW, request.url)) } catch (_: Exception) { }
                    }
                    return true
                }
            }
        }
        settingsButton.setOnClickListener { browser.loadUrl(SAFE_SEARCH_URL) }
        webView = browser
        layout.addView(browser, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(layout)
        val cookies = CookieManager.getInstance()
        intent.getStringArrayListExtra(EXTRA_COOKIES)?.take(20)?.forEach { cookie ->
            cookies.setCookie("https://lens.google.com/", cookie)
        }
        cookies.flush()
        browser.loadUrl(url)
    }

    @Deprecated("Android back navigation for API 24+")
    override fun onBackPressed() {
        val browser = webView
        if (browser != null && browser.canGoBack()) browser.goBack() else super.onBackPressed()
    }

    override fun onDestroy() {
        webView?.apply { stopLoading(); destroy() }
        webView = null
        super.onDestroy()
    }

    companion object {
        const val SAFE_SEARCH_URL = "https://www.google.com/safesearch"
        const val EXTRA_URL = "lens_url"
        const val EXTRA_COOKIES = "lens_cookies"
    }
}
