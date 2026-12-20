package org.example.saucenao

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class GoogleLensUploadTest {
    private class FakeConnection(private val code: Int, private val location: String?) :
        HttpURLConnection(URL(GoogleLensClient.UPLOAD_URL)) {
        val sent = ByteArrayOutputStream()
        var disconnected = false
        override fun connect() {}
        override fun disconnect() { disconnected = true }
        override fun usingProxy() = false
        override fun getOutputStream() = sent
        override fun getResponseCode() = code
        override fun getHeaderField(name: String?) = if (name == "Location") location else null
        override fun getHeaderFields(): Map<String, List<String>> = mapOf("Set-Cookie" to listOf("sid=test; Secure"))
    }

    @Test fun uploadsOnlyToFixedConnectionAndReturnsValidatedRedirectAndCookies() {
        val fake = FakeConnection(302, "/result")
        val result = GoogleLensClient.uploadWithConnection(byteArrayOf(1, 2, 3), 4, 5, "agent", SearchCancellation()) { fake }
        assertEquals("https://lens.google.com/result", result.url)
        assertEquals(listOf("sid=test; Secure"), result.cookies)
        assertTrue(fake.disconnected)
        assertFalse(fake.instanceFollowRedirects)
        val body = fake.sent.toByteArray()
        assertTrue(String(body, Charsets.ISO_8859_1).contains("name=\"encoded_image\""))
        assertTrue(body.toList().windowed(3).any { it == listOf<Byte>(1, 2, 3) })
    }

    @Test fun rejectsBadRedirectAndHttpErrorsWithoutFollowing() {
        for ((code, location) in listOf(302 to "https://evil.example/", 200 to "/result", 302 to null)) {
            val fake = FakeConnection(code, location)
            try {
                GoogleLensClient.uploadWithConnection(byteArrayOf(1), 1, 1, "agent", SearchCancellation()) { fake }
                fail("Expected upload failure")
            } catch (_: IOException) { }
            assertTrue(fake.disconnected)
            assertFalse(fake.instanceFollowRedirects)
        }
    }

    @Test fun cancellationBeforeUploadDoesNotOpenConnection() {
        val cancellation = SearchCancellation().apply { cancel() }
        var opened = false
        try {
            GoogleLensClient.uploadWithConnection(byteArrayOf(1), 1, 1, "agent", cancellation) {
                opened = true
                FakeConnection(302, "/result")
            }
            fail("Expected cancellation")
        } catch (_: SearchCancelledException) { }
        assertFalse(opened)
    }
}
