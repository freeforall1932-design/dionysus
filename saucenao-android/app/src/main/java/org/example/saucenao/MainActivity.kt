package org.example.saucenao

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.io.DataOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.util.concurrent.Executors

/** Minimal, foreground-only SauceNAO client. The selected image is sent only after Search is tapped. */
class MainActivity : Activity() {
    private val executor = Executors.newSingleThreadExecutor()
    private val prefs by lazy { getSharedPreferences("local_settings", MODE_PRIVATE) }
    private lateinit var keyInput: EditText
    private lateinit var status: TextView
    private var imageUri: Uri? = null

    private val pickImage = registerForActivityResultCompat()

    // Activity Result API without adding AndroidX or third-party runtime dependencies.
    private fun registerForActivityResultCompat(): (Int, Intent?) -> Unit = { _, data ->
        imageUri = data?.data
        status.text = if (imageUri == null) "No image selected" else "Image selected. It stays on-device until you search."
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(28), dp(24), dp(24))
            setBackgroundColor(0xFFF6F4FA.toInt())
        }
        val scroll = ScrollView(this).apply { addView(root) }
        setContentView(scroll)
        root.addView(TextView(this).apply {
            text = "SauceNAO Search"
            textSize = 28f
            setTextColor(0xFF201A2C.toInt())
        }, match())
        root.addView(TextView(this).apply {
            text = "Find the source of an image. Your image is uploaded to SauceNAO only when you tap Search."
            textSize = 16f
            setTextColor(0xFF625B70.toInt())
            setPadding(0, dp(10), 0, dp(24))
        }, match())
        keyInput = EditText(this).apply {
            hint = "SauceNAO API key (optional)"
            singleLine = true
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
            setText(prefs.getString("api_key", ""))
        }
        root.addView(keyInput, match())
        root.addView(TextView(this).apply {
            text = "A key is optional; SauceNAO may limit anonymous requests. The key stays in this app's private local storage."
            textSize = 13f
            setTextColor(0xFF625B70.toInt())
            setPadding(0, dp(4), 0, dp(14))
        }, match())
        root.addView(Button(this).apply {
            text = "Choose image"
            setOnClickListener {
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "image/*"
                }
                startActivityForResult(intent, PICK_IMAGE)
            }
        }, match())
        root.addView(Button(this).apply {
            text = "Search SauceNAO"
            setOnClickListener { submitSearch() }
        }, match())
        status = TextView(this).apply {
            text = "Choose an image to begin."
            textSize = 15f
            setTextColor(0xFF201A2C.toInt())
            setPadding(0, dp(20), 0, dp(8))
        }
        root.addView(status, match())
    }

    @Deprecated("Uses platform document picker to avoid an extra dependency")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == PICK_IMAGE && resultCode == Activity.RESULT_OK) pickImage(requestCode, data)
    }

    private fun submitSearch() {
        val uri = imageUri
        if (uri == null) {
            Toast.makeText(this, "Choose an image first", Toast.LENGTH_SHORT).show()
            return
        }
        val key = keyInput.text.toString().trim()
        prefs.edit().putString("api_key", key).apply()
        status.text = "Uploading to SauceNAO…"
        executor.execute {
            try {
                val response = searchSauceNAO(uri, key)
                runOnUiThread { status.text = response }
            } catch (e: Exception) {
                runOnUiThread { status.text = "Search failed: ${e.message ?: "network or image error"}" }
            }
        }
    }

    private fun searchSauceNAO(uri: Uri, key: String): String {
        val boundary = "----SauceNAO-${UUID.randomUUID()}"
        val conn = (URL("https://saucenao.com/search.php").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 15_000
            readTimeout = 30_000
            doOutput = true
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            setRequestProperty("Accept", "application/json")
        }
        try {
            DataOutputStream(conn.outputStream).use { out ->
                fun field(name: String, value: String) {
                    out.writeBytes("--$boundary\r\nContent-Disposition: form-data; name=\"$name\"\r\n\r\n$value\r\n")
                }
                if (key.isNotEmpty()) field("api_key", key)
                field("output_type", "2")
                field("numres", "10")
                out.writeBytes("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"upload\"\r\nContent-Type: application/octet-stream\r\n\r\n")
                contentResolver.openInputStream(uri)?.use { input -> input.copyTo(out) }
                    ?: throw IllegalStateException("Cannot open selected image")
                out.writeBytes("\r\n--$boundary--\r\n")
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) throw IllegalStateException("SauceNAO returned HTTP $code")
            return formatResponse(body)
        } finally {
            conn.disconnect()
        }
    }

    // Extract useful fields using the platform JSON parser; avoid a JSON dependency.
    private fun formatResponse(json: String): String {
        val root = org.json.JSONObject(json)
        val header = root.optJSONObject("header")
        val results = root.optJSONArray("results")
        val lines = mutableListOf("Results")
        if (header != null) {
            val statusCode = header.optInt("status", 0)
            if (statusCode < 0) lines.add("SauceNAO status: $statusCode")
        }
        if (results == null || results.length() == 0) return "No matches returned.\n\n" + json.take(1200)
        for (i in 0 until minOf(results.length(), 10)) {
            val result = results.optJSONObject(i) ?: continue
            val h = result.optJSONObject("header")
            val data = result.optJSONObject("data")
            val similarity = h?.optString("similarity", "") ?: ""
            val source = data?.optString("source", "")?.takeIf { it.isNotBlank() }
                ?: data?.optString("title", "")?.takeIf { it.isNotBlank() } ?: "Unknown source"
            val url = data?.optString("ext_urls", "") ?: ""
            lines.add("\n${i + 1}. $source${if (similarity.isNotEmpty()) " ($similarity%)" else ""}${if (url.isNotEmpty()) "\n$url" else ""}")
        }
        return lines.joinToString("\n")
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun match() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)

    override fun onDestroy() {
        executor.shutdownNow()
        super.onDestroy()
    }

    companion object { private const val PICK_IMAGE = 101 }
}
