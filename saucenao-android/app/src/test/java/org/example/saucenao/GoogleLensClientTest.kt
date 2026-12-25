package org.example.saucenao

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class GoogleLensClientTest {
    @Test fun acceptsOnlyHttpsGoogleResultHosts() {
        assertEquals("https://lens.google.com/result", GoogleLensClient.safeResultUrl("/result"))
        assertEquals("https://www.google.com/search?q=x", GoogleLensClient.safeResultUrl("https://www.google.com/search?q=x"))
        assertNull(GoogleLensClient.safeResultUrl("https://lens.google.com.evil.example/result"))
        assertNull(GoogleLensClient.safeResultUrl("http://lens.google.com/result"))
        assertNull(GoogleLensClient.safeResultUrl("https://evil.example/result"))
        assertNull(GoogleLensClient.safeResultUrl("https://evil.example@lens.google.com/result"))
        assertNull(GoogleLensClient.safeResultUrl("https://lens.google.com:444/result"))
        assertNull(GoogleLensClient.safeResultUrl("javascript:alert(1)"))
    }

    @Test fun cookiesAreReducedToScopedSecurePairs() {
        assertEquals("sid=abc; Secure; HttpOnly; SameSite=None", GoogleLensClient.safeCookiePair("sid=abc; Domain=evil.example; Path=/"))
        assertEquals("token=a=b; Secure; HttpOnly; SameSite=None", GoogleLensClient.safeCookiePair("token=a=b"))
        assertNull(GoogleLensClient.safeCookiePair("not-a-cookie"))
        assertNull(GoogleLensClient.safeCookiePair("bad name=value"))
        assertNull(GoogleLensClient.safeCookiePair("sid=abc\nSet-Cookie: injected=1"))
    }

    @Test fun multipartUsesPreparedJpegAndDimensions() {
        val prefix = String(GoogleLensClient.multipartPrefix("boundary", 640, 480), Charsets.US_ASCII)
        assertTrue(prefix.contains("name=\"encoded_image\"; filename=\"image.jpg\""))
        assertTrue(prefix.contains("640,480"))
        assertTrue(prefix.contains("Content-Type: image/jpeg"))
    }
}
