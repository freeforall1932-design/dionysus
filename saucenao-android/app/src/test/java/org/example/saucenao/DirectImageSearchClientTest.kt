package org.example.saucenao

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [27])
class DirectImageSearchClientTest {
    @Test
    fun parsesTraceMoeAnimeTitleSceneQuotaAndUserSelectedAniListLink() {
        val response = DirectImageSearchClient.parseTraceMoeResponse(
            """
                {
                  "error": "",
                  "quota": 100,
                  "quotaUsed": 4,
                  "result": [
                    {
                      "anilist": {
                        "id": 12345,
                        "title": {"native": "作品名", "romaji": "Sample Anime", "english": "Sample"}
                      },
                      "filename": "episode-file.mkv",
                      "episode": 7,
                      "from": 61.5,
                      "to": 63.0,
                      "similarity": 0.875
                    }
                  ]
                }
            """.trimIndent(),
        )

        assertEquals(SearchProvider.TRACE_MOE, response.provider)
        assertEquals("Daily quota: 100 · Used: 4", response.quotaSummary)
        val match = response.results.single()
        assertEquals("作品名", match.title)
        assertTrue(match.details.contains("Similarity: 87.5%"))
        assertTrue(match.details.contains("Episode: 7"))
        assertTrue(match.details.contains("Scene: 01:01–01:03"))
        assertEquals(listOf("https://anilist.co/anime/12345/"), match.urls)
    }

    @Test
    fun capsTraceMoeCandidatesAndSkipsInvalidSimilarity() {
        val rows = JSONArray()
        repeat(12) { index ->
            rows.put(JSONObject()
                .put("anilist", JSONObject().put("id", index + 1).put("title", JSONObject().put("english", "Anime $index")))
                .put("similarity", 0.8))
        }
        rows.put(JSONObject().put("similarity", 4.2))
        val response = DirectImageSearchClient.parseTraceMoeResponse(
            JSONObject().put("error", "").put("result", rows).toString(),
        )
        assertEquals(10, response.results.size)
        assertEquals("Anime 0", response.results.first().title)
        assertEquals("Anime 9", response.results.last().title)
    }

    @Test
    fun parsesAnimeTraceWorkCharacterAndConfidenceWithoutInventingLinks() {
        val response = DirectImageSearchClient.parseAnimeTraceResponse(
            """
                {
                  "code": 0,
                  "data": [
                    {
                      "not_confident": true,
                      "character": [
                        {"work": "Sample VN", "character": "Alice"},
                        {"work": "Sample VN", "character": "Bob"}
                      ]
                    }
                  ]
                }
            """.trimIndent(),
        )

        assertEquals(SearchProvider.ANIME_TRACE, response.provider)
        assertEquals(2, response.results.size)
        assertEquals("Sample VN", response.results.first().title)
        assertTrue(response.results.first().details.contains("Character: Alice"))
        assertTrue(response.results.first().details.any { it.contains("low-confidence") })
        assertTrue(response.results.first().urls.isEmpty())
    }

    @Test
    fun reportsAnimeTraceApiErrorsAndStopsCancelledSearchBeforeNetwork() {
        assertThrows(ProviderSearchException::class.java) {
            DirectImageSearchClient.parseAnimeTraceResponse("""{"code":7,"message":"Invalid image"}""")
        }

        val cancellation = SearchCancellation().apply { cancel() }
        assertThrows(SearchCancelledException::class.java) {
            DirectImageSearchClient.search(SearchProvider.TRACE_MOE, byteArrayOf(1), "", cancellation)
        }
    }

    @Test
    fun exposesOnlyTheChosenDirectApiEndpoints() {
        assertEquals("https://saucenao.com/search.php", SauceNAOClient.ENDPOINT)
        assertEquals("https://api.trace.moe/search?anilistInfo", DirectImageSearchClient.TRACE_MOE_ENDPOINT)
        assertEquals("https://api.animetrace.com/v1/search", DirectImageSearchClient.ANIME_TRACE_ENDPOINT)
    }
}
