package org.example.saucenao

import android.util.Base64
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.nio.charset.StandardCharsets
import java.util.Locale

/** One user-selected provider is contacted per Search action. */
internal enum class SearchProvider(
    val radioId: Int,
    val displayName: String,
    val description: String,
    val keyHint: String?,
    val keyHeader: String? = null,
) {
    SAUCENAO(5101, "SauceNAO", "General image-source matches", "SauceNAO API key (optional)"),
    TRACE_MOE(5102, "trace.moe", "Anime screenshot, episode, and timestamp", "trace.moe API key (optional)", "x-trace-key"),
    ANIME_TRACE(5103, "AnimeTrace", "Anime/Galgame work and character candidates", null),
}

internal data class ProviderSearchResult(
    val title: String,
    val details: List<String>,
    val urls: List<String>,
)

internal data class ProviderSearchResponse(
    val provider: SearchProvider,
    val quotaSummary: String?,
    val results: List<ProviderSearchResult>,
)

internal class ProviderSearchException(message: String, cause: Throwable? = null) : IOException(message, cause)

internal object DirectImageSearchClient {
    internal const val TRACE_MOE_ENDPOINT = "https://api.trace.moe/search?anilistInfo"
    internal const val ANIME_TRACE_ENDPOINT = "https://api.animetrace.com/v1/search"
    private const val MAX_RESPONSE_BYTES = 1024 * 1024
    private const val MAX_RESULTS = 10

    fun search(
        provider: SearchProvider,
        jpeg: ByteArray,
        apiKey: String,
        cancellation: SearchCancellation,
    ): ProviderSearchResponse {
        cancellation.throwIfCancelled()
        if (jpeg.isEmpty()) throw ProviderSearchException("The prepared image is empty.")
        if (jpeg.size > ImagePipeline.MAX_JPEG_BYTES) {
            throw ProviderSearchException("Prepared image is over 12 MiB.")
        }
        if (apiKey.any { it == '\r' || it == '\n' }) {
            throw ProviderSearchException("The API key cannot contain a line break.")
        }

        return when (provider) {
            SearchProvider.SAUCENAO -> sauceNao(jpeg, apiKey, cancellation)
            SearchProvider.TRACE_MOE -> traceMoe(jpeg, apiKey, cancellation)
            SearchProvider.ANIME_TRACE -> animeTrace(jpeg, cancellation)
        }
    }

    private fun sauceNao(jpeg: ByteArray, apiKey: String, cancellation: SearchCancellation): ProviderSearchResponse {
        val response = SauceNAOClient.search(jpeg, apiKey, cancellation)
        val quota = listOfNotNull(
            response.shortRemaining?.let { "Short-term remaining: $it" },
            response.longRemaining?.let { "Long-term remaining: $it" },
        ).joinToString(" · ").takeIf { it.isNotBlank() }
        return ProviderSearchResponse(
            provider = SearchProvider.SAUCENAO,
            quotaSummary = quota,
            results = response.results.map { result ->
                ProviderSearchResult(
                    title = result.title,
                    details = listOfNotNull(
                        result.source.takeIf { it.isNotBlank() },
                        result.indexName.takeIf { it.isNotBlank() }?.let { "Index: $it" },
                        result.similarity.takeIf { it.isNotBlank() }?.let { "Similarity: $it%" },
                        result.author.takeIf { it.isNotBlank() }?.let { "By: $it" },
                    ),
                    urls = result.urls,
                )
            },
        )
    }

    private fun traceMoe(jpeg: ByteArray, apiKey: String, cancellation: SearchCancellation): ProviderSearchResponse {
        val headers = if (apiKey.isBlank()) emptyMap() else {
            mapOf(requireNotNull(SearchProvider.TRACE_MOE.keyHeader) to apiKey.trim())
        }
        val response = post(
            provider = SearchProvider.TRACE_MOE,
            endpoint = TRACE_MOE_ENDPOINT,
            bodyLength = jpeg.size.toLong(),
            contentType = "image/jpeg",
            headers = headers,
            readTimeoutMs = 75_000,
            cancellation = cancellation,
        ) { output -> output.write(jpeg) }
        requireSuccessfulHttp(SearchProvider.TRACE_MOE, response)
        return parseTraceMoeResponse(response.body)
    }

    internal fun parseTraceMoeResponse(body: String): ProviderSearchResponse {
        val json = parseJson(body, SearchProvider.TRACE_MOE)
        val message = json.optString("error").trim().takeIf { it.isNotBlank() && it != "null" }
        if (message != null) throw ProviderSearchException("trace.moe: ${message.take(180)}")
        val rows = json.optJSONArray("result")
            ?: throw ProviderSearchException("trace.moe returned no readable result list.")
        val results = ArrayList<ProviderSearchResult>(minOf(rows.length(), MAX_RESULTS))

        for (index in 0 until minOf(rows.length(), MAX_RESULTS)) {
            val row = rows.optJSONObject(index) ?: continue
            val similarity = number(row.opt("similarity"))
            if (similarity == null || !similarity.isFinite() || similarity !in 0.0..1.0) continue

            val anilist = row.optJSONObject("anilist")
            val titleData = anilist?.optJSONObject("title")
            val filename = clean(row.optString("filename"), 220)
            val title = firstNonBlank(
                titleData?.optString("native"),
                titleData?.optString("romaji"),
                titleData?.optString("english"),
                filename,
            ) ?: "Anime scene match"

            val details = mutableListOf("Similarity: ${formatPercent(similarity * 100.0)}%")
            clean(row.opt("episode")?.toString(), 40)?.let { details += "Episode: $it" }
            val start = number(row.opt("from"))
            val end = number(row.opt("to"))
            if (start != null && start.isFinite() && start >= 0.0) {
                val range = if (end != null && end.isFinite() && end >= start) {
                    "${formatTime(start)}–${formatTime(end)}"
                } else {
                    formatTime(start)
                }
                details += "Scene: $range"
            }
            filename?.let { details += "File: $it" }

            val anilistId = anilist?.optInt("id", 0) ?: (row.opt("anilist") as? Number)?.toInt() ?: 0
            val safeLinks = if (anilistId > 0) listOf("https://anilist.co/anime/$anilistId/") else emptyList()
            results += ProviderSearchResult(title, details, safeLinks)
        }

        val quota = listOfNotNull(
            json.optIntValue("quota")?.let { "Daily quota: $it" },
            json.optIntValue("quotaUsed")?.let { "Used: $it" },
        ).joinToString(" · ").takeIf { it.isNotBlank() }
        return ProviderSearchResponse(SearchProvider.TRACE_MOE, quota, results)
    }

    private fun animeTrace(jpeg: ByteArray, cancellation: SearchCancellation): ProviderSearchResponse {
        val prefix = "{\"base64\":\"".toByteArray(StandardCharsets.US_ASCII)
        val encodedImage = Base64.encode(jpeg, Base64.NO_WRAP)
        val suffix = "\"}".toByteArray(StandardCharsets.US_ASCII)
        val requestLength = prefix.size.toLong() + encodedImage.size.toLong() + suffix.size.toLong()
        val response = post(
            provider = SearchProvider.ANIME_TRACE,
            endpoint = ANIME_TRACE_ENDPOINT,
            bodyLength = requestLength,
            contentType = "application/json; charset=utf-8",
            headers = emptyMap(),
            readTimeoutMs = 60_000,
            cancellation = cancellation,
        ) { output ->
            output.write(prefix)
            output.write(encodedImage)
            output.write(suffix)
        }
        requireSuccessfulHttp(SearchProvider.ANIME_TRACE, response)
        return parseAnimeTraceResponse(response.body)
    }

    internal fun parseAnimeTraceResponse(body: String): ProviderSearchResponse {
        val json = parseJson(body, SearchProvider.ANIME_TRACE)
        val code = json.optInt("code", Int.MIN_VALUE)
        if (code != 0) {
            val remoteMessage = clean(json.optString("message"), 160)
            throw ProviderSearchException(
                remoteMessage?.let { "AnimeTrace could not identify the image: $it" }
                    ?: "AnimeTrace could not identify the image (response code $code).",
            )
        }
        val faces = json.optJSONArray("data")
            ?: throw ProviderSearchException("AnimeTrace returned no readable result list.")
        val results = ArrayList<ProviderSearchResult>(minOf(faces.length(), MAX_RESULTS))

        outer@ for (faceIndex in 0 until faces.length()) {
            val face = faces.optJSONObject(faceIndex) ?: continue
            val characters = face.optJSONArray("character") ?: continue
            for (characterIndex in 0 until characters.length()) {
                if (results.size >= MAX_RESULTS) break@outer
                val row = characters.optJSONObject(characterIndex) ?: continue
                val work = clean(row.optString("work"), 300) ?: continue
                val character = clean(row.optString("character"), 220)
                val details = buildList {
                    character?.let { add("Character: $it") }
                    if (face.optBoolean("not_confident")) add("AnimeTrace marked this as a low-confidence candidate.")
                }
                results += ProviderSearchResult(work, details, emptyList())
            }
        }
        return ProviderSearchResponse(SearchProvider.ANIME_TRACE, null, results)
    }

    private fun post(
        provider: SearchProvider,
        endpoint: String,
        bodyLength: Long,
        contentType: String,
        headers: Map<String, String>,
        readTimeoutMs: Int,
        cancellation: SearchCancellation,
        writeBody: (OutputStream) -> Unit,
    ): HttpResponse {
        if (bodyLength <= 0L || bodyLength > ImagePipeline.MAX_JPEG_BYTES.toLong() * 2L) {
            throw ProviderSearchException("The encoded request exceeds the app's size limit.")
        }
        val connection = (URL(endpoint).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 15_000
            readTimeout = readTimeoutMs
            doOutput = true
            useCaches = false
            instanceFollowRedirects = false
            setFixedLengthStreamingMode(bodyLength)
            setRequestProperty("Content-Type", contentType)
            setRequestProperty("Accept", "application/json")
            headers.forEach { (name, value) -> setRequestProperty(name, value) }
        }

        try {
            cancellation.attach(connection)
            cancellation.throwIfCancelled()
            connection.outputStream.use { output ->
                writeBody(output)
                output.flush()
            }
            cancellation.throwIfCancelled()
            val status = connection.responseCode
            val input = if (status in 200..299) connection.inputStream else connection.errorStream
            val responseBody = input?.use { readBoundedResponse(it, cancellation) }.orEmpty()
            cancellation.throwIfCancelled()
            return HttpResponse(status, responseBody)
        } catch (e: SearchCancelledException) {
            throw e
        } catch (e: ProviderSearchException) {
            throw e
        } catch (e: SocketTimeoutException) {
            if (cancellation.isCancelled) throw SearchCancelledException()
            throw ProviderSearchException("${provider.displayName} did not respond in time. Try again later.", e)
        } catch (e: IOException) {
            if (cancellation.isCancelled || Thread.currentThread().isInterrupted) throw SearchCancelledException()
            throw ProviderSearchException("Could not reach ${provider.displayName}. Check your connection and try again.", e)
        } finally {
            cancellation.detach(connection)
            connection.disconnect()
        }
    }

    private fun readBoundedResponse(input: InputStream, cancellation: SearchCancellation): String {
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(8192)
        var total = 0
        while (true) {
            cancellation.throwIfCancelled()
            val count = input.read(buffer)
            if (count < 0) break
            total += count
            if (total > MAX_RESPONSE_BYTES) {
                throw ProviderSearchException("${MAX_RESPONSE_BYTES / 1024} KiB response limit exceeded.")
            }
            output.write(buffer, 0, count)
        }
        return String(output.toByteArray(), StandardCharsets.UTF_8)
    }

    private fun requireSuccessfulHttp(provider: SearchProvider, response: HttpResponse) {
        if (response.status in 200..299) return
        val detail = parseJsonOrNull(response.body)?.let { json ->
            clean(json.optString("error"), 150) ?: clean(json.optString("message"), 150)
        }
        val base = when (response.status) {
            402, 429 -> "${provider.displayName} quota or rate limit reached. Wait before trying again."
            401, 403 -> "${provider.displayName} rejected this request. Check access or the optional API key."
            in 300..399 -> "${provider.displayName} returned a redirect. The app did not forward the image to another host."
            else -> "${provider.displayName} returned HTTP ${response.status}."
        }
        throw ProviderSearchException(detail?.let { "$base Details: $it" } ?: base)
    }

    private fun parseJson(body: String, provider: SearchProvider): JSONObject {
        if (body.isBlank()) throw ProviderSearchException("${provider.displayName} returned an empty response.")
        return try {
            JSONObject(body)
        } catch (e: JSONException) {
            throw ProviderSearchException("${provider.displayName} returned a response the app could not read.", e)
        }
    }

    private fun parseJsonOrNull(body: String): JSONObject? = try {
        JSONObject(body)
    } catch (_: JSONException) {
        null
    }

    private fun JSONObject.optIntValue(key: String): String? {
        val value = opt(key) ?: return null
        return when (value) {
            is Number -> value.toInt().toString()
            is String -> value.toIntOrNull()?.toString()
            else -> null
        }
    }

    private fun number(value: Any?): Double? = when (value) {
        is Number -> value.toDouble()
        is String -> value.toDoubleOrNull()
        else -> null
    }

    private fun clean(value: Any?, limit: Int): String? = value?.toString()?.trim()
        ?.takeIf { it.isNotEmpty() && !it.equals("null", ignoreCase = true) }
        ?.take(limit)

    private fun firstNonBlank(vararg values: String?): String? = values.firstNotNullOfOrNull { value ->
        value?.trim()?.takeIf { it.isNotEmpty() && !it.equals("null", ignoreCase = true) }?.take(300)
    }

    private fun formatPercent(value: Double): String = String.format(Locale.ROOT, "%.1f", value)

    private fun formatTime(seconds: Double): String {
        val totalSeconds = seconds.toLong()
        val hours = totalSeconds / 3600
        val minutes = (totalSeconds % 3600) / 60
        val remainder = totalSeconds % 60
        return if (hours > 0) String.format(Locale.ROOT, "%d:%02d:%02d", hours, minutes, remainder)
        else String.format(Locale.ROOT, "%02d:%02d", minutes, remainder)
    }

    private data class HttpResponse(val status: Int, val body: String)
}
