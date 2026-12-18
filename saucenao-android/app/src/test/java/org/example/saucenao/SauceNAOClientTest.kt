package org.example.saucenao

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.json.JSONArray
import org.json.JSONObject
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [27])
class SauceNAOClientTest {
    @Test
    fun parsesMatchDetailsQuotaAndOnlySafeWebLinks() {
        val json = """
            {
              "header": {
                "status": 0,
                "message": "Success",
                "short_remaining": 3,
                "long_remaining": "22"
              },
              "results": [
                {
                  "header": {"index_name": "Anime", "similarity": "97.45"},
                  "data": {
                    "title": "A sample result",
                    "source": "Episode 4",
                    "author": "Creator",
                    "ext_urls": [
                      "https://example.org/work/1",
                      "javascript:alert(1)",
                      "ftp://example.org/file",
                      "https://name:secret@example.org/private",
                      "http://mirror.example.net/item"
                    ]
                  }
                }
              ]
            }
        """.trimIndent()

        val response = SauceNAOClient.parseResponse(json)

        assertEquals(0, response.apiStatus)
        assertEquals("Success", response.apiMessage)
        assertEquals("3", response.shortRemaining)
        assertEquals("22", response.longRemaining)
        assertEquals(1, response.results.size)
        val match = response.results.single()
        assertEquals("A sample result", match.title)
        assertEquals("Episode 4", match.source)
        assertEquals("Anime", match.indexName)
        assertEquals("97.45", match.similarity)
        assertEquals("Creator", match.author)
        assertEquals(listOf("https://example.org/work/1", "http://mirror.example.net/item"), match.urls)
    }

    @Test
    fun supportsStringUrlAndEmptyResults() {
        val response = SauceNAOClient.parseResponse(
            """{"header":{"status":0},"results":[{"data":{"ext_urls":"https://example.org/"}}]}""",
        )
        assertEquals("Image match", response.results.single().title)
        assertEquals(listOf("https://example.org/"), response.results.single().urls)

        val empty = SauceNAOClient.parseResponse("""{"header":{"status":0},"results":[]}""")
        assertTrue(empty.results.isEmpty())
        assertNull(empty.apiMessage)
    }

    @Test
    fun capsParsedResultsAndDiscardsMalformedResultEntries() {
        val results = JSONArray()
        repeat(12) { index ->
            results.put(JSONObject().put("data", JSONObject().put("title", "Match $index")))
        }
        results.put("not-an-object")
        val response = SauceNAOClient.parseResponse(
            JSONObject().put("header", JSONObject().put("status", 0)).put("results", results).toString(),
        )

        assertEquals(10, response.results.size)
        assertEquals("Match 0", response.results.first().title)
        assertEquals("Match 9", response.results.last().title)
    }

    @Test
    fun keepsApiLimitMessageAndRejectsNonWebSchemes() {
        val response = SauceNAOClient.parseResponse(
            """{"header":{"status":-1,"message":"Daily search limit reached"},"results":[{"data":{"ext_urls":["file:///private/item","//example.org/path","https://safe.example/path"]}}]}""",
        )
        assertEquals(-1, response.apiStatus)
        assertTrue(response.apiMessage.orEmpty().contains("limit"))
        assertEquals(listOf("https://safe.example/path"), response.results.single().urls)
    }

    @Test
    fun cancelledBeforeStartDoesNotOpenARequest() {
        val cancellation = SearchCancellation()
        cancellation.cancel()

        assertThrows(SearchCancelledException::class.java) {
            SauceNAOClient.search(byteArrayOf(1), "", cancellation)
        }
    }

    @Test
    fun sauceNaoClientUsesItsFixedDirectEndpoint() {
        assertEquals("https://saucenao.com/search.php", SauceNAOClient.ENDPOINT)
        assertTrue(SauceNAOClient.ENDPOINT.startsWith("https://saucenao.com/"))
        assertFalse(SauceNAOClient.ENDPOINT.contains("rimg.us"))
    }
}
