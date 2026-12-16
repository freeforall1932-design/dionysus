package org.example.saucenao

import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.net.SocketTimeoutException
import java.nio.charset.StandardCharsets
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean

internal data class SauceNAOSearchResult(
    val title: String,
    val source: String,
    val indexName: String,
    val similarity: String,
    val author: String,
    val urls: List<String>,
)

internal data class SauceNAOResponse(
    val apiStatus: Int,
    val apiMessage: String?,
    val shortRemaining: String?,
    val longRemaining: String?,
    val results: List<SauceNAOSearchResult>,
)

internal class SauceNAOException(message: String, cause: Throwable? = null) : IOException(message, cause)
internal class SearchCancelledException : IOException("Search cancelled.")

/** Disconnects the active HTTP request when the user cancels or leaves the activity. */
internal class SearchCancellation {
    private val cancelled = AtomicBoolean(false)
    @Volatile private var connection: HttpURLConnection? = null

    val isCancelled: Boolean get() = cancelled.get()

    fun cancel() {
        cancelled.set(true)
        connection?.disconnect()
    }

    fun attach(activeConnection: HttpURLConnection) {
        connection = activeConnection
        if (cancelled.get()) {
            activeConnection.disconnect()
            throw SearchCancelledException()
        }
        throwIfCancelled()
    }

    fun detach(activeConnection: HttpURLConnection) {
        if (connection === activeConnection) connection = null
    }

    fun throwIfCancelled() {
        if (cancelled.get() || Thread.currentThread().isInterrupted) {
            throw SearchCancelledException()
        }
    }
}

/** Direct, foreground-only client. This class never contacts an image-hosting or analytics service. */
internal object SauceNAOClient {
    internal const val ENDPOINT = "https://saucenao.com/search.php"
    private const val CONNECT_TIMEOUT_MS = 15_000
    private const val READ_TIMEOUT_MS = 45_000
    private const val MAX_RESPONSE_BYTES = 1024 * 1024
    private const val MAX_RESULTS = 10

    fun search(
        jpeg: ByteArray,
        apiKey: String,
        cancellation: SearchCancellation? = null,
    ): SauceNAOResponse {
        cancellation?.throwIfCancelled()
        if (jpeg.isEmpty()) throw SauceNAOException("The prepared image is empty.")
        if (jpeg.size > ImagePipeline.MAX_JPEG_BYTES) {
            throw SauceNAOException("Prepared image is over 12 MiB.")
        }
        if (apiKey.any { it == '\r' || it == '\n' }) {
            throw SauceNAOException("The API key cannot contain a line break.")
        }

        val boundary = "----SauceNAO-${UUID.randomUUID()}"
        val prefix = multipartPrefix(boundary, apiKey.trim())
        val suffix = "\r\n--$boundary--\r\n".toByteArray(StandardCharsets.US_ASCII)
        val requestLength = prefix.size.toLong() + jpeg.size.toLong() + suffix.size.toLong()
        val connection = (URL(ENDPOINT).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = CONNECT_TIMEOUT_MS
            readTimeout = READ_TIMEOUT_MS
            doOutput = true
            useCaches = false
            instanceFollowRedirects = false
            setFixedLengthStreamingMode(requestLength)
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            setRequestProperty("Accept", "application/json")
        }

        try {
            cancellation?.attach(connection)
            cancellation?.throwIfCancelled()
            connection.outputStream.use { output ->
                output.write(prefix)
                output.write(jpeg)
                output.write(suffix)
                output.flush()
            }

            cancellation?.throwIfCancelled()
            val httpCode = connection.responseCode
            val responseStream = if (httpCode in 200..299) connection.inputStream else connection.errorStream
            val body = responseStream?.use { readBoundedResponse(it, cancellation) }.orEmpty()
            cancellation?.throwIfCancelled()
            if (httpCode !in 200..299) throw httpError(httpCode, body)

            val parsed = parseResponse(body)
            if (parsed.apiStatus < 0) throw apiError(parsed)
            return parsed
        } catch (e: SearchCancelledException) {
            throw e
        } catch (e: SauceNAOException) {
            throw e
        } catch (e: SocketTimeoutException) {
            if (cancellation?.isCancelled == true) throw SearchCancelledException()
            throw SauceNAOException("SauceNAO did not respond in time. Try again when your connection is available.", e)
        } catch (e: JSONException) {
            throw SauceNAOException("SauceNAO returned a response the app could not read.", e)
        } catch (e: IOException) {
            if (cancellation?.isCancelled == true || Thread.currentThread().isInterrupted) {
                throw SearchCancelledException()
            }
            throw SauceNAOException("Could not reach SauceNAO. Check your connection and try again.", e)
        } finally {
            cancellation?.detach(connection)
            connection.disconnect()
        }
    }

    private fun multipartPrefix(boundary: String, apiKey: String): ByteArray {
        val output = ByteArrayOutputStream()
        fun writeAscii(value: String) = output.write(value.toByteArray(StandardCharsets.US_ASCII))
        fun writeField(name: String, value: String) {
            writeAscii("--$boundary\r\n")
            writeAscii("Content-Disposition: form-data; name=\"$name\"\r\n\r\n")
            output.write(value.toByteArray(StandardCharsets.UTF_8))
            writeAscii("\r\n")
        }

        if (apiKey.isNotEmpty()) writeField("api_key", apiKey)
        writeField("output_type", "2")
        writeField("numres", MAX_RESULTS.toString())
        writeAscii("--$boundary\r\n")
        writeAscii("Content-Disposition: form-data; name=\"file\"; filename=\"search-image.jpg\"\r\n")
        writeAscii("Content-Type: image/jpeg\r\n\r\n")
        return output.toByteArray()
    }

    private fun readBoundedResponse(input: InputStream, cancellation: SearchCancellation?): String {
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(8192)
        var total = 0
        while (true) {
            cancellation?.throwIfCancelled()
            val count = input.read(buffer)
            if (count < 0) break
            total += count
            if (total > MAX_RESPONSE_BYTES) {
                throw SauceNAOException("SauceNAO's response was larger than the app allows.")
            }
            output.write(buffer, 0, count)
        }
        return String(output.toByteArray(), StandardCharsets.UTF_8)
    }

    private fun httpError(code: Int, body: String): SauceNAOException {
        val header = try {
            JSONObject(body).optJSONObject("header")
        } catch (_: JSONException) {
            null
        }
        val apiStatus = header?.optInt("status")
        val remoteMessage = header?.optString("message")?.takeIf { it.isNotBlank() && it != "null" }
        val detail = apiStatus?.let { " (API status $it)" }.orEmpty()
        val rateLimited = code == 429 || remoteMessage?.contains("limit", true) == true ||
            remoteMessage?.contains("quota", true) == true || remoteMessage?.contains("rate", true) == true
        val message = when {
            rateLimited -> "SauceNAO rate-limited this request. Wait before searching again.$detail"
            code == 401 || code == 403 -> "SauceNAO rejected the request (HTTP $code). Check the API key or access.$detail"
            code in 300..399 -> "SauceNAO returned an unexpected redirect (HTTP $code). The app did not forward the image or key to another host.$detail"
            else -> "SauceNAO returned HTTP $code.$detail"
        }
        return SauceNAOException(remoteMessage?.let { "$message Details: ${it.take(160)}" } ?: message)
    }

    private fun apiError(response: SauceNAOResponse): SauceNAOException {
        val remoteMessage = response.apiMessage
        val lower = remoteMessage?.lowercase().orEmpty()
        val message = when {
            "limit" in lower || "quota" in lower || "rate" in lower || "remaining" in lower ->
                "SauceNAO reports an API limit. Wait before searching again (status ${response.apiStatus})."
            "key" in lower || "auth" in lower ->
                "SauceNAO could not authenticate this request. Check the optional API key (status ${response.apiStatus})."
            else -> "SauceNAO could not complete this search (API status ${response.apiStatus}). Check the key or request limits."
        }
        return SauceNAOException(remoteMessage?.let { "$message Details: ${it.take(160)}" } ?: message)
    }

    @Throws(JSONException::class)
    internal fun parseResponse(json: String): SauceNAOResponse {
        if (json.isBlank()) throw SauceNAOException("SauceNAO returned an empty response.")
        val root = JSONObject(json)
        val header = root.optJSONObject("header")
            ?: throw SauceNAOException("SauceNAO's response did not include a status header.")
        val status = header.optInt("status", 0)
        val resultsArray = root.optJSONArray("results") ?: JSONArray()
        val results = ArrayList<SauceNAOSearchResult>(minOf(resultsArray.length(), MAX_RESULTS))

        for (index in 0 until minOf(resultsArray.length(), MAX_RESULTS)) {
            val result = resultsArray.optJSONObject(index) ?: continue
            val resultHeader = result.optJSONObject("header") ?: JSONObject()
            val data = result.optJSONObject("data") ?: JSONObject()
            val source = nonBlank(data.optString("source"))
            val title = nonBlank(data.optString("title")) ?: source ?: "Image match"
            val author = listOf("author", "author_name", "member_name", "artist", "creator")
                .firstNotNullOfOrNull { field -> nonBlank(data.optString(field)) }
                .orEmpty()
            results += SauceNAOSearchResult(
                title = title,
                source = source.orEmpty(),
                indexName = nonBlank(resultHeader.optString("index_name"), 120).orEmpty(),
                similarity = nonBlank(resultHeader.optString("similarity"), 24).orEmpty(),
                author = author,
                urls = readUrls(data.opt("ext_urls")),
            )
        }

        return SauceNAOResponse(
            apiStatus = status,
            apiMessage = nonBlank(header.optString("message"), 240),
            shortRemaining = header.optStringValue("short_remaining"),
            longRemaining = header.optStringValue("long_remaining"),
            results = results,
        )
    }

    private fun readUrls(value: Any?): List<String> {
        val candidates = when (value) {
            is JSONArray -> (0 until value.length()).mapNotNull { index ->
                value.optString(index).takeIf { it.isNotBlank() }
            }
            is String -> listOf(value)
            else -> emptyList()
        }
        return candidates.asSequence()
            .map { it.trim() }
            .filter { it.length <= 2048 }
            .distinct()
            .filter(::isSafeWebUrl)
            .take(3)
            .toList()
    }

    private fun isSafeWebUrl(value: String): Boolean = try {
        val uri = URI(value)
        uri.isAbsolute && !uri.host.isNullOrBlank() && uri.rawUserInfo == null &&
            (uri.scheme.equals("https", ignoreCase = true) || uri.scheme.equals("http", ignoreCase = true))
    } catch (_: Exception) {
        false
    }

    private fun JSONObject.optStringValue(key: String): String? {
        val value = opt(key) ?: return null
        val text = value.toString().trim()
        return text.takeIf { it.isNotEmpty() && !it.equals("null", ignoreCase = true) }?.take(32)
    }

    private fun nonBlank(value: String?, maxLength: Int = 300): String? =
        value?.trim()?.takeIf { it.isNotEmpty() && it != "null" }?.take(maxLength)
}
