package com.protishruti.app

import com.protishruti.app.data.CheckResult
import com.protishruti.app.data.Flag
import com.protishruti.app.data.amountFrom
import com.protishruti.app.data.answerShareText
import com.protishruti.app.data.askForFlag
import com.protishruti.app.data.explanation
import com.protishruti.app.data.money
import com.protishruti.app.data.notCheckedWords
import com.protishruti.app.data.resultShareText
import com.protishruti.app.data.verdict
import com.protishruti.app.ui.cited
import com.protishruti.app.ui.highlighted
import com.protishruti.app.ui.withoutButtons
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class WordsTest {
    private val names = legalNow.caps.namesBn

    @Test fun numbers() {
        assertEquals("১,৬৫,০০০", money(165000.0)); assertEquals("৭৮,৯৯০", money(78990.0)); assertEquals("৫০০", money(500.0))
        assertEquals("১,২৩,৪৫,৬৭৮", money(12345678.0))
        assertEquals(400000.0, amountFrom("৪,০০,০০০ টাকা"), 0.0); assertEquals(400000.0, amountFrom("400000.50"), 0.0); assertEquals(0.0, amountFrom("কত?"), 0.0)
    }

    @Test fun noFlagsIsNeverAllClear() {
        val none = checkResult("check_no_flags")
        val v = verdict(none.flags)
        assertNull(v.severity)
        assertEquals("দেখানো কাগজে অমিল পাওয়া যায়নি", v.title)
        assertTrue("এর মানে চাকরিটি নিরাপদ, তা নয়" in v.text)
        val shared = resultShareText(none, null)
        assertTrue("এর মানে চাকরিটি নিরাপদ, তা নয়" in shared)
        // the word "safe" only ever appears in the sentence that denies it
        assertEquals(1, Regex("নিরাপদ").findAll(shared).count())
        // an information-only flag gives the same careful verdict
        assertEquals(v.title, verdict(listOf(Flag(ruleId = "R08", severity = "info"))).title)
    }

    @Test fun noFlagsIsNotDrawnInGreen() {
        org.junit.Assert.assertNotEquals(com.protishruti.app.ui.Ink.green, com.protishruti.app.ui.severityColor(null))
        assertEquals("মিল কম, ফোন করে নিশ্চিত হোন", com.protishruti.app.data.matchWords(answer("ask_fact").copy(confidence = "low")))
    }

    @Test fun verdictCounts() {
        assertEquals("৩টি গুরুতর অমিল পাওয়া গেছে", verdict(checkResult("check_mismatch").flags).title)
        assertEquals("১টি বিষয়ে সতর্ক থাকুন", verdict(listOf(Flag(severity = "warning"))).title)
    }

    @Test fun notCheckedLinesAreInBangla() {
        val known = checkResult("check_mismatch").notChecked + checkResult("check_no_flags").notChecked +
            "No documents were provided, so nothing could be compared" +
            "Unreadable on document: all fields (could not read contract.pdf: ValueError: bad\nimage)"
        known.forEach { assertFalse(it, notCheckedWords(it).contains(Regex("[A-Za-z]{3}"))) }
        assertTrue("JOD" in notCheckedWords("Salary on contract (no exchange rate for JOD)"))
        assertTrue("RL-1234" in notCheckedWords("Agency licence RL-1234 (only a sample agency list is loaded)"))
        assertTrue(notCheckedWords("Salary on payslip (currency not clear)").startsWith("বেতনের স্লিপ"))
        assertEquals("Something new", notCheckedWords("Something new"))
        assertFalse("Whether the documents" in checkResult("check_no_flags").explanation())
    }

    /** The follow-up questions must stay the same as askForFlag in the website. */
    @Test fun followUpQuestionsMatchTheWebsite() {
        val r = checkResult("check_mismatch")
        assertEquals("সৌদি আরব যেতে ৪,০০,০০০ টাকা দিয়েছি, বেশি হয়েছে?", askForFlag(Flag(ruleId = "R05"), r.promise, names))
        val site = File("../../frontend/index.html").readText()
        (1..12).map { "R%02d".format(it) }.filter { it != "R09" }.forEach { id ->
            val q = askForFlag(Flag(ruleId = id), CheckResult().promise, names)!!
            assertTrue("$id: $q", "'$q'" in site)
        }
        assertNull(askForFlag(Flag(ruleId = "R09"), r.promise, names))
    }

    @Test fun sharedResultHasTheEssentialsAndNoLinkByDefault() {
        val r = checkResult("check_mismatch")
        val text = resultShareText(r, null)
        listOf("কাগজে লেখা কাজ আর প্রতিশ্রুত কাজ আলাদা", "যা যাচাই করা যায়নি", "১৬১৩৫", "আইনি তথ্য, আইনি পরামর্শ নয়।").forEach { assertTrue(it, it in text) }
        assertFalse("http" in text || r.recordId!! in text)
        assertTrue(resultShareText(r, "https://x/api/records/1").contains("https://x/api/records/1"))
    }

    @Test fun sharedAnswer() {
        val text = answerShareText(answer("ask_fact"))
        assertTrue("[1]" in text && "সূত্র:" in text && "১৬১৩৫" in text)
        assertEquals(1, Regex("আইনি পরামর্শ নয়").findAll(text).count())
    }

    @Test fun citationsAndHighlights() {
        val a = answer("ask_fact")
        val tapped = mutableListOf<Int>()
        val text = cited("ক [1] খ [9]", setOf(1)) { tapped += it }
        assertEquals("ক [সূত্র ১] খ [৯]", text.text)
        assertEquals(1, text.getLinkAnnotations(0, text.length).size)
        val s = a.sources.first { it.id == "fees#3" }
        assertEquals(s.text, highlighted(s.text, a.highlights.getValue(s.id)).text)
        assertEquals(2, highlighted(s.text, a.highlights.getValue(s.id)).spanStyles.size)
        assertEquals("কখ", highlighted("কখ", listOf("নেই")).text)
    }

    @Test fun spokenTextHasNoMarks() = assertEquals(listOf("ক খ", "গ"), Speech.spoken("ক [1]খ\n• গ\n(আইনি তথ্য, আইনি পরামর্শ নয়।)"))

    @Test fun capsAreForMen() {
        assertEquals(165000.0, com.protishruti.app.data.capFor(165000.0, "SA", "male"))
        assertEquals(0.0, com.protishruti.app.data.capFor(165000.0, "SA", "female_domestic"))
        assertEquals(listOf(null, null), listOf(com.protishruti.app.data.capFor(1.0, "QA", "female_domestic"), com.protishruti.app.data.capFor(1.0, "SA", "female_other")))
        assertEquals("2026-12-27", com.protishruti.app.data.isoDate(com.protishruti.app.data.utcTime("2026-12-27")!!))
        assertEquals("", com.protishruti.app.ui.withoutButtons("<div class=\"actions top\"><button>x</button></div>"))
    }

    @Test fun recordPageLosesItsScriptButton() =
        assertEquals("<main>a</main>", withoutButtons("<main>a<div class=\"actions\"><button onclick=\"print()\">x</button></div></main>"))
}
