package com.protishruti.app

import com.protishruti.app.data.Api
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.CheckResult
import com.protishruti.app.data.Problem
import com.protishruti.app.data.PublicConfig
import com.protishruti.app.data.Upload
import com.protishruti.app.data.errorDetail
import com.protishruti.app.data.problemFor
import com.protishruti.app.data.words
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.util.concurrent.TimeUnit

class ApiTest {
    private val server = MockWebServer()
    @Before fun start() = server.start()
    @After fun stop() = server.close()
    private fun api(timeout: Long = 10) = Api(server.url("/").toString().trimEnd('/'), timeout)
    private fun reply(body: String, code: Int = 200) = server.enqueue(MockResponse.Builder().code(code).body(body).build())
    private fun problem(block: suspend () -> Unit): Problem = runBlocking {
        try { block(); throw AssertionError("no error") } catch (e: ApiException) { e.problem }
    }

    @Test fun readsEveryFixture() {
        val r = checkResult("check_mismatch")
        assertTrue(r.flags.map { it.ruleId }.containsAll(listOf("R01", "R02", "R05", "R07")))
        assertEquals(400_000.0, r.promise.feesPaid.single().amountBdt!!, 0.0)
        assertNull(r.flags.first { it.ruleId == "R07" }.promised)
        assertEquals(64, r.recordHash!!.length)
        assertTrue(checkResult("check_no_flags").flags.isEmpty())
        assertEquals(299_220.0, answer("ask_fact").compare!!.overBdt!!, 0.0)
        assertTrue(answer("ask_extractive").sources.isNotEmpty())
        assertEquals("no_match", answer("ask_no_match").mode)
        assertEquals(15, legal.caps.capsBdt.size)
        assertTrue(topics.isNotEmpty())
        val config = Api.parse(PublicConfig.serializer(), fixture("public_config"))
        assertFalse(config.asrEnabled || config.readsPhotos)
        assertNull(config.whatsappLink)
    }

    @Test fun acceptsUnknownNullAndMissingFields() {
        val r = Api.parse(CheckResult.serializer(), """{"new":{"a":1},"transcript":null,"flags":[{"rule_id":"R99","severity":"info","title_bn":"x","refs":null}],"promise":{"fees_paid":null}}""")
        assertEquals("R99", r.flags.single().ruleId)
        val a = Api.parse(com.protishruti.app.data.Answer.serializer(), """{"mode":"generated","grounding":"passed","note":"n","table":null}""")
        assertEquals("passed", a.grounding)
    }

    @Test fun errorsBecomeProblemsAndRawTextIsNeverShown() {
        assertEquals("Send audio, a transcript, or promise_json.", errorDetail(fixture("error_400")))
        assertEquals("Field required", errorDetail(fixture("error_422")))
        assertNull(errorDetail("<html>Bad gateway</html>"))
        assertEquals(Problem.BAD_INPUT, problemFor(400, fixture("error_400")))
        assertEquals(Problem.BAD_INPUT, problemFor(422, fixture("error_422")))
        assertEquals(Problem.VOICE_OFF, problemFor(400, """{"detail":"ASR is disabled. Set ASR_ENABLED=true"}"""))
        assertEquals(Problem.VOICE_FAILED, problemFor(400, """{"detail":"Speech-to-text failed (429): limit"}"""))
        assertEquals(Problem.TOO_LARGE, problemFor(400, """{"detail":"Voice note is larger than 25 MB; send a shorter one."}"""))
        assertEquals(Problem.SERVER, problemFor(502, "<html>"))
        assertEquals(Problem.NOT_FOUND, problemFor(404, """{"detail":"Record not found"}"""))
        Problem.entries.forEach { assertFalse(it.words(), it.words().contains(Regex("[A-Za-z]"))) }
    }

    @Test fun textWithNothingToCheckGetsACalmAnswer() {
        assertEquals(Problem.NO_FACTS, problemFor(422, """{"detail":"x","code":"no_facts"}"""))
        assertEquals(Problem.UPSET, problemFor(422, """{"detail":"x","code":"no_facts_upset"}"""))
        assertTrue("১৬১৩৫" in Problem.UPSET.words())
    }

    @Test fun anOlderServerSwitchesNothingNewOn() {
        val f = Api.parse(PublicConfig.serializer(), """{"features":{"complaint":true}}""").features
        assertTrue(f.readAloud); assertFalse(f.publicQa || f.updateNotice)
        assertTrue(legal.checkLinks.isEmpty() && legal.official.fees == null)
        val now = Api.parse(PublicConfig.serializer(), fixture("public_config")).features
        assertTrue(now.readAloud && now.publicQa && now.updateNotice)
        assertEquals(4, legalNow.checkLinks.size)
    }

    @Test fun badRepliesAreNotCrashes() {
        reply("<html>sleeping</html>")
        assertEquals(Problem.SERVER, problem { api().config() })
        reply("{\"detail\":\"Server error: KeyError\"}", 500)
        assertEquals(Problem.SERVER, problem { api().ask("x") })
        val url = server.url("/").toString().trimEnd('/')
        server.close()
        assertEquals(Problem.OFFLINE, problem { Api(url).health() })
    }

    @Test fun slowServerTimesOut() {
        server.enqueue(MockResponse.Builder().headersDelay(5, TimeUnit.SECONDS).body("{}").build())
        assertEquals(Problem.TIMEOUT, problem { api(timeout = 1).health() })
    }

    @Test fun checkSendsTheRightForm() = runBlocking {
        reply(fixture("check_mismatch"))
        val file = File.createTempFile("doc", ".jpg").apply { writeText("JPEG") }
        api().check("সৌদি", true, Upload(file, "voice-note.m4a", "audio/mp4"),
            listOf(Upload(file, "document-1.jpg", "image/jpeg"), Upload(file, "document-2.jpg", "image/jpeg")), listOf(Upload(file, "payslip-1.jpg", "image/jpeg")))
        val request = server.takeRequest()
        val body = request.body!!.utf8()
        assertEquals("/api/check", request.url.encodedPath)
        listOf("name=\"transcript\"", "সৌদি", "name=\"from_voice\"", "filename=\"voice-note.m4a\"", "filename=\"document-1.jpg\"",
            "filename=\"document-2.jpg\"", "name=\"payslips\"; filename=\"payslip-1.jpg\"").forEach { assertTrue(it, it in body) }
    }

    @Test fun cancellingStopsWaiting() = runBlocking {
        server.enqueue(MockResponse.Builder().headersDelay(8, TimeUnit.SECONDS).body("{}").build())
        val start = System.nanoTime()
        val job = launch(Dispatchers.IO) { api().health() }
        delay(300)
        job.cancelAndJoin()
        assertTrue((System.nanoTime() - start) / 1e9 < 4)
    }
}
