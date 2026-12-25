package org.example.saucenao

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.nio.charset.StandardCharsets
import java.util.UUID

/** Unofficial Google Lens web upload flow; it may change without notice. */
internal object GoogleLensClient {
    const val UPLOAD_URL = "https://lens.google.com/v3/upload?ep=ccm&re=df"
    private val base = URI("https://lens.google.com/")
    private val allowedHosts = setOf("lens.google.com", "www.google.com", "accounts.google.com")

    data class Result(val url: String, val cookies: ArrayList<String>)

    /** Keep only a cookie name/value pair; never trust attributes from an intent. */
    fun safeCookiePair(cookie: String): String? {
        if (cookie.length > 4096 || cookie.contains('\n') || cookie.contains('\r')) return null
        val pair = cookie.substringBefore(';').trim()
        val separator = pair.indexOf('=')
        if (separator <= 0) return null
        val name = pair.substring(0, separator)
        if (name.any {
            it !in 'A'..'Z' && it !in 'a'..'z' && it !in '0'..'9' && it !in "-._"
        }) return null
        return "$pair; Secure; HttpOnly; SameSite=None"
    }

    fun safeResultUrl(location: String): String? = try {
        val uri = base.resolve(location)
        if (uri.scheme.equals("https", true) && uri.host?.lowercase() in allowedHosts &&
            uri.rawUserInfo == null && (uri.port == -1 || uri.port == 443)
        ) uri.toASCIIString() else null
    } catch (_: Exception) { null }

    internal fun multipartPrefix(boundary: String, width: Int, height: Int): ByteArray = (
        "--$boundary\r\nContent-Disposition: form-data; name=\"processed_image_dimensions\"\r\n\r\n" +
            "$width,$height\r\n--$boundary\r\nContent-Disposition: form-data; name=\"sbisrc\"\r\n\r\n" +
            "cr_1_0_0\r\n--$boundary\r\nContent-Disposition: form-data; name=\"encoded_image\"; " +
            "filename=\"image.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n"
        ).toByteArray(StandardCharsets.US_ASCII)

    fun upload(jpeg: ByteArray, width: Int, height: Int, userAgent: String, cancellation: SearchCancellation): Result =
        uploadWithConnection(jpeg, width, height, userAgent, cancellation) { URL(UPLOAD_URL).openConnection() as HttpURLConnection }

    internal fun uploadWithConnection(
        jpeg: ByteArray, width: Int, height: Int, userAgent: String, cancellation: SearchCancellation,
        connectionFactory: () -> HttpURLConnection,
    ): Result {
        if (jpeg.isEmpty() || jpeg.size > ImagePipeline.MAX_JPEG_BYTES || width <= 0 || height <= 0) {
            throw IOException("Invalid prepared image.")
        }
        val boundary = "----Lens${UUID.randomUUID()}"
        val prefix = multipartPrefix(boundary, width, height)
        val suffix = "\r\n--$boundary--\r\n".toByteArray(StandardCharsets.US_ASCII)
        cancellation.throwIfCancelled()
        val connection = connectionFactory().apply {
            requestMethod = "POST"
            connectTimeout = 15_000
            readTimeout = 45_000
            doOutput = true
            useCaches = false
            instanceFollowRedirects = false
            setFixedLengthStreamingMode(prefix.size.toLong() + jpeg.size + suffix.size)
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            setRequestProperty("User-Agent", userAgent)
            setRequestProperty("X-Client-Side-Image-Upload", "true")
        }
        try {
            cancellation.attach(connection)
            cancellation.throwIfCancelled()
            connection.outputStream.use { out ->
                out.write(prefix)
                out.write(jpeg)
                out.write(suffix)
            }
            cancellation.throwIfCancelled()
            val status = connection.responseCode
            if (status !in 300..399) throw IOException("Google Lens returned HTTP $status. Its unofficial upload flow may have changed.")
            val location = connection.getHeaderField("Location") ?: throw IOException("Google Lens did not return a result address.")
            val resultUrl = safeResultUrl(location) ?: throw IOException("Google Lens returned an unexpected result address.")
            val cookies = ArrayList<String>()
            connection.headerFields.forEach { (name, values) ->
                if (name.equals("Set-Cookie", true)) {
                    values?.take(20)?.filter { it.length <= 4096 && !it.contains('\n') && !it.contains('\r') }?.let(cookies::addAll)
                }
            }
            cancellation.throwIfCancelled()
            return Result(resultUrl, cookies)
        } catch (e: IOException) {
            if (cancellation.isCancelled || Thread.currentThread().isInterrupted) throw SearchCancelledException()
            throw e
        } finally {
            cancellation.detach(connection)
            connection.disconnect()
        }
    }
}
