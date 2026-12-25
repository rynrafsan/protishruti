package com.protishruti.app

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The app's bundled text must be the website's text, word for word. */
class ContentTest {
    private fun strings(e: JsonElement): List<String> = when (e) {
        is JsonObject -> e.filterKeys { it != "_note" }.values.flatMap(::strings)
        is JsonArray -> e.flatMap(::strings)
        is JsonPrimitive -> if (e.isString) listOf(e.content) else emptyList()
    }

    private fun squeeze(s: String) = s.replace(Regex("\\s+"), "")

    @Test fun everyTextIsOnTheWebsite() {
        val html = File("../../frontend/index.html").readText()
        val body = html.substringAfter("<body>").replace("&lt;", "<").replace("&amp;", "&")
        val withoutEnglish = body.replace(Regex("<span class=\"en\"[^>]*>.*?</span>"), "")
        val plain = squeeze(withoutEnglish.replace(Regex("<[^>]+>"), "")) + squeeze(body)
        val missing = strings(Json.parseToJsonElement(File("src/main/assets/content.json").readText())).filter { squeeze(it) !in plain }
        assertEquals(emptyList<String>(), missing)
    }

    @Test fun coversTheWholeWebsite() {
        val c = content
        assertEquals((1..12).map { "R%02d".format(it) }, c.journey.stages.flatMap { it.rules }.map { it.id }.sorted())
        assertEquals(7, c.rights.laws.size) // section 26 got its own card
        assertEquals(3, c.samples.size)
        val numbers = c.help.lanes.flatMap { it.steps }.mapNotNull { it.call?.number }
        assertEquals(listOf("16135", "16699", "+8809610102030"), numbers)
        assertTrue(c.help.lanes.flatMap { it.steps }.any { it.draft != null })
        assertTrue("চার মাস" in c.help.reality && "৯৯৯" in c.help.emergency)
    }
}
