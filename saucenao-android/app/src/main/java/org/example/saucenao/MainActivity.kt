package org.example.saucenao

import android.app.Activity
import android.content.ClipData
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.net.VpnService
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.webkit.WebSettings
import android.view.Gravity
import android.view.WindowInsets
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import java.net.URI
import java.util.Locale
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.Future

/** Foreground-only image search; only the provider chosen by the user receives the image. */
class MainActivity : Activity() {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()

    private lateinit var previewImage: ImageView
    private lateinit var previewPlaceholder: TextView
    private lateinit var providerGroup: RadioGroup
    private lateinit var uploadDisclosure: TextView
    private lateinit var keyInput: EditText
    private lateinit var keyHelp: TextView
    private val providerOptions = mutableListOf<RadioButton>()
    private lateinit var chooseButton: Button
    private lateinit var cropButton: Button
    private lateinit var clearButton: Button
    private lateinit var requireVpn: CheckBox
    private lateinit var vpnStatus: TextView
    private lateinit var vpnConnect: Button
    private lateinit var vpnDisconnect: Button
    private lateinit var shareButton: Button
    private lateinit var googleButton: Button
    private lateinit var searchButton: Button
    private lateinit var cancelButton: Button
    private lateinit var progress: ProgressBar
    private lateinit var status: TextView
    private lateinit var resultHeading: TextView
    private lateinit var resultSummary: TextView
    private lateinit var resultsContainer: LinearLayout

    private var visible = false
    private val vpnListener: () -> Unit = {
        runOnUiThread {
            if (visible && !isDestroyed) {
                renderVpnStatus()
                if (requireVpn.isChecked && !EmbeddedVpn.isUp() && isSearching) {
                    cancelSearch()
                    status.text = "VPN tunnel stopped; upload cancelled. Data already sent cannot be recalled."
                }
                updateControls()
            }
        }
    }
    private var selectedProvider = SearchProvider.SAUCENAO
    private var selectedUri: Uri? = null
    private var selectedBitmap: Bitmap? = null
    private var isCropped = false
    private var isLoadingImage = false
    private var isSearching = false
    private var activeSearchName = ""
    private var operationVersion = 0L
    private var activeTask: Future<*>? = null
    private var activeCancellation: SearchCancellation? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(createScreen())

        // Restore the provider before the image, so the disclosure text under
        // the radio buttons already names the right service.
        savedInstanceState?.getString(STATE_SELECTED_PROVIDER)?.let { saved ->
            SearchProvider.values().firstOrNull { it.name == saved }?.let { provider ->
                selectedProvider = provider
                providerGroup.check(provider.radioId)
                renderProviderInfo()
            }
        }

        val restoredUri = savedInstanceState?.getString(STATE_SELECTED_URI)
        if (!restoredUri.isNullOrBlank()) {
            val uri = Uri.parse(restoredUri)
            // A restored URI is only usable when the persistable read grant
            // still exists. Checking the URI's shape alone used to pass, and
            // the real failure then surfaced later as a generic read error.
            if (!isRestorableImageUri(uri) || !hasPersistedReadPermission(uri)) {
                status.text = "The saved image permission is no longer available. Choose the image again."
            } else {
                loadImage(uri, savedInstanceState.getBoolean(STATE_CROPPED, false))
            }
        }
    }

    private fun createScreen(): View {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(22), dp(20), dp(28))
            setBackgroundColor(0xFFF6F4FA.toInt())
        }
        val baseInset = dp(8)
        val scroll = ScrollView(this).apply {
            isFillViewport = true
            setPadding(baseInset, baseInset, baseInset, baseInset)
            setOnApplyWindowInsetsListener { view, insets ->
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.VANILLA_ICE_CREAM) {
                    val bars = insets.getInsets(WindowInsets.Type.systemBars())
                    view.setPadding(baseInset + bars.left, baseInset + bars.top, baseInset + bars.right, baseInset + bars.bottom)
                } else {
                    view.setPadding(baseInset, baseInset, baseInset, baseInset)
                }
                insets
            }
            addView(content)
        }

        content.addView(TextView(this).apply {
            text = "Reverse Image Search"
            textSize = 27f
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            setTextColor(0xFF201A2C.toInt())
        }, match())
        content.addView(TextView(this).apply {
            text = "Choose one search service and an image. Search sends a resized image to that service only. Sharing the original with another app is a separate action."
            textSize = 15f
            setTextColor(0xFF625B70.toInt())
            setPadding(0, dp(8), 0, dp(10))
        }, match())
        content.addView(TextView(this).apply {
            text = "Choose a Proton WireGuard config and connect before searching. A started tunnel does not prove connectivity or unrestricted results. Android lockdown is needed to block traffic outside VPN."
            textSize = 12f
            setPadding(0, 0, 0, dp(4))
        }, match())
        content.addView(button("Choose Proton WireGuard configuration") { chooseVpnConfig() }, match())
        vpnConnect = button("Connect VPN") { connectVpn() }
        content.addView(vpnConnect, match())
        vpnDisconnect = button("Disconnect VPN") { disconnectVpn() }
        content.addView(vpnDisconnect, match())
        vpnStatus = TextView(this).apply { textSize = 12f }
        content.addView(vpnStatus, match())
        requireVpn = CheckBox(this).apply {
            text = "Require this app's VPN tunnel before starting a search"
            setOnCheckedChangeListener { _, _ -> updateControls() }
        }
        content.addView(requireVpn, match())
        content.addView(TextView(this).apply {
            text = "This check is not a kill switch: it cannot verify routing or prevent all leaks. Use a verified external VPN with system lockdown when required."
            textSize = 12f
        }, match())
        content.addView(button("Open VPN settings") { openNetworkSettings(Settings.ACTION_VPN_SETTINGS) }, match())
        content.addView(button("Open network and DNS settings") { openNetworkSettings(Settings.ACTION_WIRELESS_SETTINGS) }, match())
        content.addView(TextView(this).apply {
            text = "Search service"
            textSize = 17f
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            setTextColor(0xFF201A2C.toInt())
        }, match())
        providerGroup = RadioGroup(this).apply {
            orientation = LinearLayout.VERTICAL
            SearchProvider.values().forEach { provider ->
                val option = RadioButton(this@MainActivity).apply {
                    id = provider.radioId
                    text = "${provider.displayName} — ${provider.description}"
                }
                providerOptions += option
                addView(option, match())
            }
        }
        content.addView(providerGroup, match())
        uploadDisclosure = TextView(this).apply {
            textSize = 12f
            setTextColor(0xFF625B70.toInt())
            setPadding(0, 0, 0, dp(12))
        }
        content.addView(uploadDisclosure, match())

        val previewFrame = FrameLayout(this).apply {
            setBackgroundColor(Color.WHITE)
            minimumHeight = dp(230)
        }
        previewImage = ImageView(this).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = "Selected image preview"
            visibility = View.GONE
        }
        previewPlaceholder = TextView(this).apply {
            text = "No image selected"
            textSize = 15f
            gravity = Gravity.CENTER
            setTextColor(0xFF756D80.toInt())
        }
        previewFrame.addView(previewImage, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            dp(270),
        ))
        previewFrame.addView(previewPlaceholder, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            dp(270),
        ))
        content.addView(previewFrame, match())
        addSpace(content, 10)

        chooseButton = button("Choose image") { chooseImage() }
        content.addView(chooseButton, match())
        val imageActions = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        cropButton = button("Center-crop square") { cropImage() }
        clearButton = button("Clear image") { clearImage() }
        imageActions.addView(cropButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            marginEnd = dp(6)
        })
        imageActions.addView(clearButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            marginStart = dp(6)
        })
        content.addView(imageActions, match())
        shareButton = button("Share original image for Google Lens") { shareForLens() }
        content.addView(shareButton, match())
        content.addView(TextView(this).apply {
            text = "Choose Google Lens in the share sheet if available. The original file, not the crop or resized preview, is shared with the app you choose. Results open there, not in this app."
            textSize = 12f
            setTextColor(0xFF625B70.toInt())
        }, match())

        content.addView(TextView(this).apply {
            text = "The crop is centered and processed in memory. Clear and choose again to undo it."
            textSize = 12f
            setTextColor(0xFF625B70.toInt())
            setPadding(0, 0, 0, dp(12))
        }, match())

        keyInput = EditText(this).apply {
            hint = SearchProvider.SAUCENAO.keyHint
            setSingleLine(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
            contentDescription = "Optional provider API key. Not saved by this app."
            setSaveEnabled(false)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
            }
        }
        content.addView(keyInput, match())
        keyHelp = TextView(this).apply {
            textSize = 12f
            setTextColor(0xFF625B70.toInt())
            setPadding(0, dp(3), 0, dp(10))
        }
        content.addView(keyHelp, match())

        content.addView(TextView(this).apply {
            text = "Google search uploads the resized preview directly to Google and opens its results here. This unofficial web flow may stop working. Google's cookies and privacy terms apply."
            textSize = 12f
            setTextColor(0xFF625B70.toInt())
        }, match())
        content.addView(button("Google SafeSearch settings") {
            startActivity(Intent(this, GoogleLensActivity::class.java).putExtra(
                GoogleLensActivity.EXTRA_URL, GoogleLensActivity.SAFE_SEARCH_URL,
            ))
        }, match())
        googleButton = button("Search Google Lens") { submitGoogleSearch() }
        content.addView(googleButton, match())
        searchButton = button("Search ${SearchProvider.SAUCENAO.displayName}") { submitSearch() }
        content.addView(searchButton, match())
        cancelButton = button("Cancel search") { cancelSearch() }.apply {
            visibility = View.GONE
        }
        content.addView(cancelButton, match())
        progress = ProgressBar(this).apply {
            isIndeterminate = true
            visibility = View.GONE
        }
        content.addView(progress, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT,
        ).apply {
            gravity = Gravity.CENTER_HORIZONTAL
            topMargin = dp(10)
        })

        status = TextView(this).apply {
            text = "Choose an image to begin. Nothing is uploaded until you tap Search ${SearchProvider.SAUCENAO.displayName}."
            textSize = 14f
            setTextColor(0xFF201A2C.toInt())
            setPadding(0, dp(12), 0, dp(12))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        content.addView(status, match())

        resultHeading = TextView(this).apply {
            text = "Matches"
            textSize = 21f
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            setTextColor(0xFF201A2C.toInt())
            visibility = View.GONE
            setPadding(0, dp(4), 0, dp(4))
        }
        content.addView(resultHeading, match())
        resultSummary = TextView(this).apply {
            textSize = 13f
            setTextColor(0xFF625B70.toInt())
            visibility = View.GONE
            setPadding(0, 0, 0, dp(8))
        }
        content.addView(resultSummary, match())
        resultsContainer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        content.addView(resultsContainer, match())

        providerGroup.setOnCheckedChangeListener { _, checkedId ->
            SearchProvider.values().firstOrNull { it.radioId == checkedId }?.let(::selectProvider)
        }
        providerGroup.check(SearchProvider.SAUCENAO.radioId)
        renderProviderInfo()
        updateControls()
        renderVpnStatus()
        return scroll
    }

    private fun chooseVpnConfig() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        startActivityForResult(intent, REQUEST_VPN_CONFIG)
    }

    private fun connectVpn() {
        if (!EmbeddedVpn.hasConfig()) {
            vpnStatus.text = "Choose a Proton WireGuard configuration first."
            return
        }
        val permission = VpnService.prepare(this)
        if (permission != null) startActivityForResult(permission, REQUEST_VPN_PERMISSION)
        else startVpn()
    }

    private fun startVpn() {
        vpnStatus.text = "Starting VPN…"
        vpnConnect.isEnabled = false
        vpnDisconnect.isEnabled = false
        EmbeddedVpn.connect(applicationContext) { message ->
            runOnUiThread { if (!isDestroyed) renderVpnStatus(message) }
        }
    }

    private fun disconnectVpn() {
        vpnStatus.text = "Stopping VPN…"
        vpnConnect.isEnabled = false
        vpnDisconnect.isEnabled = false
        EmbeddedVpn.disconnect(applicationContext) { message ->
            runOnUiThread { if (!isDestroyed) renderVpnStatus(message) }
        }
    }

    private fun renderVpnStatus(message: String = EmbeddedVpn.status()) {
        vpnStatus.text = message
        vpnConnect.isEnabled = !EmbeddedVpn.isBusy()
        vpnDisconnect.isEnabled = !EmbeddedVpn.isBusy() && EmbeddedVpn.isUp()
    }

    private fun openNetworkSettings(action: String) {
        try {
            startActivity(Intent(action))
        } catch (_: android.content.ActivityNotFoundException) {
            status.text = "Network settings are unavailable on this device. Open Android Settings manually."
        }
    }

    private fun shareForLens() {
        val uri = selectedUri ?: return
        val send = Intent(Intent.ACTION_SEND).apply {
            type = contentResolver.getType(uri)?.takeIf { it.startsWith("image/", true) } ?: "image/*"
            putExtra(Intent.EXTRA_STREAM, uri)
            clipData = ClipData.newRawUri("Selected image", uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        try {
            startActivity(Intent.createChooser(send, "Share original image to Google Lens"))
        } catch (_: android.content.ActivityNotFoundException) {
            status.text = "No app is available to share this image. Open Google Lens and select it there."
        } catch (_: SecurityException) {
            status.text = "Could not share this image. Choose it again or open it in Google Lens."
        }
    }

    private fun chooseImage() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "image/*"
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            addFlags(Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        }
        startActivityForResult(intent, REQUEST_PICK_IMAGE)
    }

    @Deprecated("Uses the platform document picker to avoid an extra runtime dependency")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQUEST_VPN_PERMISSION) {
            if (resultCode == Activity.RESULT_OK) startVpn()
            else renderVpnStatus("VPN permission not granted; no tunnel was started.")
            return
        }
        if (requestCode == REQUEST_VPN_CONFIG) {
            val configUri = data?.data
            if (resultCode == Activity.RESULT_OK && configUri != null) {
                vpnStatus.text = "Reading VPN configuration…"
                vpnConnect.isEnabled = false
                vpnDisconnect.isEnabled = false
                EmbeddedVpn.loadConfig(applicationContext, configUri) { message ->
                    runOnUiThread { if (!isDestroyed) renderVpnStatus(message) }
                }
            }
            return
        }
        if (requestCode != REQUEST_PICK_IMAGE || resultCode != Activity.RESULT_OK) return
        val uri = data?.data
        if (uri == null) {
            status.text = "The picker did not return an image. Choose one to try again."
            return
        }
        if (uri.scheme == android.content.ContentResolver.SCHEME_CONTENT) {
            try {
                contentResolver.takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION,
                )
            } catch (_: SecurityException) {
                // Some providers only offer a temporary grant; it remains usable
                // for this activity but is not promised to survive process death.
            }
        }
        loadImage(uri, cropToSquare = false)
    }

    private fun loadImage(uri: Uri, cropToSquare: Boolean) {
        operationVersion += 1
        val version = operationVersion
        activeCancellation?.cancel()
        activeCancellation = null
        activeTask?.cancel(true)
        previewImage.setImageDrawable(null)
        selectedBitmap?.takeUnless { it.isRecycled }?.recycle()
        selectedBitmap = null
        selectedUri = uri
        isCropped = cropToSquare
        isLoadingImage = true
        isSearching = false
        previewImage.visibility = View.GONE
        previewPlaceholder.visibility = View.VISIBLE
        previewPlaceholder.text = "Preparing preview on this device…"
        clearResults()
        status.text = "Reading the selected image locally. No network request is made yet."
        updateControls()

        activeTask = executor.submit {
            var decoded: Bitmap? = null
            try {
                val mime = contentResolver.getType(uri)
                if (mime != null && !mime.startsWith("image/", ignoreCase = true)) {
                    throw UnsupportedImageException("That file is not an image. Choose an image to continue.")
                }
                val original = ImagePipeline.decodeForPreview(contentResolver, uri)
                decoded = original
                val bitmap = if (cropToSquare) ImagePipeline.centerCropSquare(original) else original
                if (bitmap !== original) original.recycle()
                runOnUiThread {
                    if (version != operationVersion || isFinishing || isDestroyed) {
                        bitmap.takeUnless { it.isRecycled }?.recycle()
                        return@runOnUiThread
                    }
                    selectedBitmap = bitmap
                    isCropped = cropToSquare
                    isLoadingImage = false
                    activeTask = null
                    previewImage.setImageBitmap(bitmap)
                    previewImage.visibility = View.VISIBLE
                    previewPlaceholder.visibility = View.GONE
                    status.text = if (cropToSquare) {
                        "Square-cropped image ready. It remains on-device until you search."
                    } else {
                        "Image ready. A resized JPEG copy remains on-device until you search."
                    }
                    updateControls()
                }
            } catch (e: Exception) {
                decoded?.takeUnless { it.isRecycled }?.recycle()
                runOnUiThread {
                    if (version != operationVersion || isFinishing || isDestroyed) return@runOnUiThread
                    selectedUri = null
                    selectedBitmap = null
                    isLoadingImage = false
                    activeTask = null
                    isCropped = false
                    previewImage.setImageDrawable(null)
                    previewImage.visibility = View.GONE
                    previewPlaceholder.visibility = View.VISIBLE
                    previewPlaceholder.text = "No image selected"
                    status.text = imageReadError(e)
                    updateControls()
                }
            }
        }
    }

    private fun cropImage() {
        val current = selectedBitmap ?: return
        if (isCropped || current.width == current.height) return
        try {
            val square = ImagePipeline.centerCropSquare(current)
            selectedBitmap = square
            isCropped = true
            previewImage.setImageBitmap(square)
            if (square !== current) current.recycle()
            status.text = "Center-cropped image stays local until you tap Search ${selectedProvider.displayName}."
            updateControls()
        } catch (e: Exception) {
            status.text = "Could not crop this image: ${e.message ?: "try choosing it again"}"
        }
    }

    private fun clearImage() {
        operationVersion += 1
        activeCancellation?.cancel()
        activeCancellation = null
        activeTask?.cancel(true)
        activeTask = null
        selectedUri = null
        previewImage.setImageDrawable(null)
        selectedBitmap?.takeUnless { it.isRecycled }?.recycle()
        selectedBitmap = null
        isCropped = false
        isLoadingImage = false
        isSearching = false
        previewImage.visibility = View.GONE
        previewPlaceholder.text = "No image selected"
        previewPlaceholder.visibility = View.VISIBLE
        clearResults()
        status.text = "Image cleared. Choose another image when ready."
        updateControls()
    }

    private fun submitSearch() {
        val bitmap = selectedBitmap
        if (bitmap == null) {
            status.text = "Choose an image and wait for its preview before searching."
            return
        }
        if (isSearching || isLoadingImage) return
        if (requireVpn.isChecked && !EmbeddedVpn.isUp()) {
            status.text = "Start the VPN tunnel before searching."
            return
        }

        val provider = selectedProvider
        val apiKey = if (provider.keyHint != null) keyInput.text?.toString()?.trim().orEmpty() else ""
        val version = ++operationVersion
        val cancellation = SearchCancellation()
        activeCancellation = cancellation
        isSearching = true
        clearResults()
        activeSearchName = provider.displayName
        status.text = "Preparing a resized JPEG and sending it directly to ${provider.displayName}…"
        updateControls()

        activeTask = executor.submit {
            try {
                cancellation.throwIfCancelled()
                val jpeg = ImagePipeline.encodeJpeg(bitmap)
                cancellation.throwIfCancelled()
                val response = DirectImageSearchClient.search(provider, jpeg, apiKey, cancellation)
                runOnUiThread {
                    if (version != operationVersion || isFinishing || isDestroyed) return@runOnUiThread
                    isSearching = false
                    activeTask = null
                    activeCancellation = null
                    status.text = if (response.results.isEmpty()) {
                        "${provider.displayName} returned no matches for this image."
                    } else {
                        "${provider.displayName} search finished. Choose a source link below to open it."
                    }
                    showResults(response)
                    updateControls()
                }
            } catch (e: Exception) {
                runOnUiThread {
                    if (version != operationVersion || isFinishing || isDestroyed) return@runOnUiThread
                    isSearching = false
                    activeTask = null
                    activeCancellation = null
                    status.text = e.message?.take(240) ?: "Search failed. Check your connection and try again."
                    resultHeading.visibility = View.GONE
                    resultSummary.visibility = View.GONE
                    resultsContainer.removeAllViews()
                    updateControls()
                }
            }
        }
    }

    private fun submitGoogleSearch() {
        val bitmap = selectedBitmap ?: return
        if (isSearching || isLoadingImage) return
        if (requireVpn.isChecked && !EmbeddedVpn.isUp()) {
            status.text = "Start the VPN tunnel before searching."
            return
        }
        val width = bitmap.width
        val height = bitmap.height
        val userAgent = WebSettings.getDefaultUserAgent(this)
        val cancellation = SearchCancellation()
        activeCancellation = cancellation
        val version = ++operationVersion
        activeSearchName = "Google Lens"
        isSearching = true
        status.text = "Preparing and sending the image directly to Google Lens…"
        updateControls()
        activeTask = executor.submit {
            try {
                val jpeg = ImagePipeline.encodeJpeg(bitmap)
                cancellation.throwIfCancelled()
                val result = GoogleLensClient.upload(jpeg, width, height, userAgent, cancellation)
                runOnUiThread {
                    if (version != operationVersion || isFinishing || isDestroyed) return@runOnUiThread
                    isSearching = false
                    activeTask = null
                    activeCancellation = null
                    status.text = "Google Lens upload complete. Results open in the app."
                    updateControls()
                    startActivity(Intent(this, GoogleLensActivity::class.java).apply {
                        putExtra(GoogleLensActivity.EXTRA_URL, result.url)
                        putStringArrayListExtra(GoogleLensActivity.EXTRA_COOKIES, result.cookies)
                    })
                }
            } catch (e: Exception) {
                runOnUiThread {
                    if (version != operationVersion || isFinishing || isDestroyed) return@runOnUiThread
                    isSearching = false
                    activeTask = null
                    activeCancellation = null
                    status.text = e.message?.take(240) ?: "Google Lens search failed."
                    updateControls()
                }
            }
        }
    }

    private fun cancelSearch() {
        if (!isSearching) return
        operationVersion += 1
        activeCancellation?.cancel()
        activeCancellation = null
        activeTask?.cancel(true)
        activeTask = null
        isSearching = false
        status.text = "Search cancelled. If upload had already started, ${activeSearchName.ifBlank { selectedProvider.displayName }} may have received the image."
        updateControls()
    }

    private fun showResults(response: ProviderSearchResponse) {
        resultHeading.visibility = View.VISIBLE
        resultSummary.visibility = View.VISIBLE
        resultsContainer.removeAllViews()

        resultSummary.text = buildString {
            append(response.provider.displayName)
            append(" · ${response.results.size} result${if (response.results.size == 1) "" else "s"}")
            response.quotaSummary?.takeIf { it.isNotBlank() }?.let { append(" · ").append(it) }
        }

        if (response.results.isEmpty()) {
            resultsContainer.addView(TextView(this).apply {
                text = "No matches were returned for this image."
                textSize = 15f
                setTextColor(0xFF625B70.toInt())
                setPadding(0, dp(8), 0, dp(16))
            }, match())
            return
        }

        response.results.forEachIndexed { index, result ->
            resultsContainer.addView(createResultCard(index + 1, result), matchWithMargins(bottom = 10))
        }
    }

    private fun createResultCard(number: Int, result: ProviderSearchResult): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(12), dp(14), dp(12))
            setBackgroundColor(Color.WHITE)
        }
        card.addView(TextView(this).apply {
            text = "$number. ${result.title}"
            textSize = 17f
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            setTextColor(0xFF201A2C.toInt())
        }, match())

        val details = result.details.filter { it.isNotBlank() }.take(8)
        if (details.isNotEmpty()) {
            card.addView(TextView(this).apply {
                text = details.joinToString("\n")
                textSize = 13f
                setTextColor(0xFF625B70.toInt())
                setPadding(0, dp(6), 0, dp(6))
            }, match())
        }

        if (result.urls.isEmpty()) {
            card.addView(TextView(this).apply {
                text = "No safe HTTP/HTTPS source link was returned."
                textSize = 12f
                setTextColor(0xFF625B70.toInt())
            }, match())
        } else {
            result.urls.forEach { link ->
                val host = runCatching { URI(link).host }.getOrNull()?.lowercase(Locale.ROOT) ?: "source site"
                card.addView(button("Open $host") { openSource(link) }, match())
            }
        }
        return card
    }

    private fun openSource(rawUrl: String) {
        val uri = try {
            val parsed = URI(rawUrl)
            if (!parsed.isAbsolute || parsed.host.isNullOrBlank() || parsed.rawUserInfo != null ||
                !(parsed.scheme.equals("https", true) || parsed.scheme.equals("http", true))
            ) {
                status.text = "That result link is not a supported web address."
                return
            }
            Uri.parse(rawUrl)
        } catch (_: Exception) {
            status.text = "That result link is not a supported web address."
            return
        }

        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: Exception) {
            status.text = "No browser is available to open this source."
        }
    }

    private fun selectProvider(provider: SearchProvider) {
        val changed = provider != selectedProvider
        if (changed) {
            selectedProvider = provider
            keyInput.text?.clear()
            clearResults()
        }
        renderProviderInfo()
        if (changed && !isLoadingImage && !isSearching) {
            status.text = if (selectedBitmap != null) {
                "${provider.displayName} selected. The image stays local until you tap Search."
            } else {
                "${provider.displayName} selected. Choose an image; nothing is sent until you tap Search."
            }
        }
        updateControls()
    }

    private fun renderProviderInfo() {
        val provider = selectedProvider
        searchButton.text = "Search ${provider.displayName}"
        val keyHint = provider.keyHint
        keyInput.visibility = if (keyHint == null) View.GONE else View.VISIBLE
        keyHelp.visibility = if (keyHint == null) View.GONE else View.VISIBLE
        if (keyHint != null) {
            keyInput.hint = keyHint
            keyInput.contentDescription = "$keyHint. Not saved by this app."
            keyHelp.text = "Optional key stays in memory only and is sent directly to ${provider.displayName}."
        }
        uploadDisclosure.text = "A resized JPEG is sent directly to ${provider.displayName} only after you tap Search ${provider.displayName}. Unselected services are not contacted; review the selected service's privacy terms before searching."
    }

    private fun clearResults() {
        resultHeading.visibility = View.GONE
        resultSummary.visibility = View.GONE
        resultsContainer.removeAllViews()
    }

    private fun updateControls() {
        val busy = isLoadingImage || isSearching
        val hasImage = selectedBitmap != null
        chooseButton.isEnabled = !busy
        providerOptions.forEach { it.isEnabled = !busy }
        keyInput.isEnabled = !busy
        cropButton.isEnabled = !busy && hasImage && !isCropped && selectedBitmap?.width != selectedBitmap?.height
        clearButton.isEnabled = !busy && (hasImage || selectedUri != null)
        val vpnReady = !requireVpn.isChecked || EmbeddedVpn.isUp()
        requireVpn.isEnabled = !busy
        googleButton.isEnabled = !busy && hasImage && vpnReady
        searchButton.isEnabled = !busy && hasImage && vpnReady
        shareButton.isEnabled = !busy && hasImage && selectedUri != null
        cancelButton.visibility = if (isSearching) View.VISIBLE else View.GONE
        progress.visibility = if (busy) View.VISIBLE else View.GONE
    }

    /**
     * True when this app still holds a persistable read grant for [uri].
     *
     * A URI restored from instance state is only usable when the grant
     * survived; providers that only offer a temporary grant lose it when the
     * process dies, and the restored URI then points at nothing readable.
     */
    private fun hasPersistedReadPermission(uri: Uri): Boolean {
        if (uri.scheme != android.content.ContentResolver.SCHEME_CONTENT) return false
        return try {
            val granted = contentResolver.persistedUriPermissions
                .filter { it.isReadPermission }
                .map { it.uri }
            hasReadGrant(granted, uri)
        } catch (_: Exception) {
            false
        }
    }

    private fun imageReadError(error: Exception): String = when (error) {
        is SecurityException -> "Permission to read that image was not available. Choose it again."
        is ImageTooLargeException -> error.message ?: "Image is too large. Choose a smaller image."
        is UnsupportedImageException -> error.message ?: "That file is not a supported image."
        else -> "Could not read that image. Try a smaller or supported image."
    }

    private fun button(label: String, action: () -> Unit): Button = Button(this).apply {
        text = label
        setOnClickListener { action() }
    }

    private fun addSpace(parent: LinearLayout, heightDp: Int) {
        parent.addView(View(this), LinearLayout.LayoutParams(1, dp(heightDp)))
    }

    private fun match() = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT,
    )

    private fun matchWithMargins(bottom: Int = 0) = match().apply {
        bottomMargin = dp(bottom)
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    override fun onSaveInstanceState(outState: Bundle) {
        selectedUri?.let { outState.putString(STATE_SELECTED_URI, it.toString()) }
        outState.putBoolean(STATE_CROPPED, isCropped)
        outState.putString(STATE_SELECTED_PROVIDER, selectedProvider.name)
        super.onSaveInstanceState(outState)
    }

    override fun onStart() {
        super.onStart()
        visible = true
        EmbeddedVpn.addListener(vpnListener)
        renderVpnStatus()
        updateControls()
    }

    override fun onResume() {
        super.onResume()
        if (::vpnStatus.isInitialized) renderVpnStatus()
    }

    override fun onStop() {
        visible = false
        EmbeddedVpn.removeListener(vpnListener)
        if (isSearching) cancelSearch()
        super.onStop()
    }

    override fun onDestroy() {
        operationVersion += 1
        activeCancellation?.cancel()
        activeCancellation = null
        activeTask?.cancel(true)
        executor.shutdownNow()
        if (::previewImage.isInitialized) previewImage.setImageDrawable(null)
        // The bitmap is deliberately NOT recycled here. shutdownNow() only
        // interrupts the worker; it may still be inside ImagePipeline.encodeJpeg
        // reading these pixels, and recycling underneath it crashes the app.
        // The garbage collector reclaims it; nothing else holds a reference.
        selectedBitmap = null
        if (::keyInput.isInitialized) keyInput.text?.clear()
        super.onDestroy()
    }

    companion object {
        /**
         * The URI shape a restored image must have: a content:// document URI
         * with an authority. This says nothing about whether the permission
         * still exists — see [MainActivity.hasPersistedReadPermission].
         */
        internal fun isRestorableImageUri(uri: Uri): Boolean =
            uri.scheme == android.content.ContentResolver.SCHEME_CONTENT && !uri.host.isNullOrBlank()

        /**
         * True when [uri] is among the URIs this app holds a read grant for.
         * Kept as a pure function so it can be tested without a device.
         */
        internal fun hasReadGrant(granted: Collection<Uri>, uri: Uri): Boolean =
            granted.any { it == uri }

        private const val REQUEST_PICK_IMAGE = 101
        private const val REQUEST_VPN_CONFIG = 102
        private const val REQUEST_VPN_PERMISSION = 103
        internal const val STATE_SELECTED_URI = "selected_uri"
        internal const val STATE_CROPPED = "selected_image_cropped"
        internal const val STATE_SELECTED_PROVIDER = "selected_provider"
    }
}
