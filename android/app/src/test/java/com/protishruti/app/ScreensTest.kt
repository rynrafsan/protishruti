package com.protishruti.app

import android.graphics.Bitmap
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.Density
import com.protishruti.app.data.HistoryEntry
import com.protishruti.app.data.PublicConfig
import com.protishruti.app.ui.AskScreen
import com.protishruti.app.ui.ChannelsScreen
import com.protishruti.app.ui.CheckActions
import com.protishruti.app.ui.CheckScreen
import com.protishruti.app.ui.EveryoneScreen
import com.protishruti.app.ui.FeesScreen
import com.protishruti.app.ui.Frame
import com.protishruti.app.ui.ComplaintScreen
import com.protishruti.app.ui.ConsentDialog
import com.protishruti.app.ui.DeadlineDays
import com.protishruti.app.ui.HelpScreen
import com.protishruti.app.ui.HistoryScreen
import com.protishruti.app.ui.HomeScreen
import com.protishruti.app.ui.NoticeScreen
import com.protishruti.app.ui.ProtishrutiTheme
import com.protishruti.app.ui.ResultScreen
import com.protishruti.app.ui.RightsScreen
import com.protishruti.app.ui.SafetyScreen
import com.protishruti.app.ui.ShareQuestion
import com.protishruti.app.ui.SharedScreen
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.ParameterizedRobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/** Draws every screen on a 360 dp wide phone, at normal and double font size, and saves it in build/screens. */
@RunWith(ParameterizedRobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(qualifiers = "w360dp-h9000dp-mdpi")
class ScreensTest(private val font: Float) {
    companion object {
        @JvmStatic @ParameterizedRobolectricTestRunner.Parameters(name = "font {0}") fun fonts() = listOf(arrayOf<Any>(1f), arrayOf<Any>(2f))
        private val names = legalNow.caps.namesBn
        private val live = PublicConfig("groq", true, "groq", true)
    }

    @get:Rule val rule = createComposeRule()

    private fun draw(name: String, tab: Screen, body: @Composable () -> Unit) {
        rule.setContent {
            val d = LocalDensity.current
            CompositionLocalProvider(LocalDensity provides Density(d.density, font)) {
                ProtishrutiTheme { Frame(tab, tab != Screen.HOME, {}, {}, body) }
            }
        }
        check(name)
    }

    private fun check(name: String) {
        rule.waitForIdle()
        val out = File("build/screens").apply { mkdirs() }
        rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, File(out, "$name-${font.toInt()}x.png").outputStream())
        val small = mutableListOf<String>(); val cut = mutableListOf<String>(); val silent = mutableListOf<String>()
        fun words(n: SemanticsNode) = n.config.getOrNull(SemanticsProperties.Text)?.joinToString { it.text } ?: n.config.getOrNull(SemanticsProperties.ContentDescription)?.joinToString()
        // nothing to measure where a part is scrolled out of sight
        fun List<SemanticsNode>.visible() = filter { it.boundsInRoot.let { b -> b.width > 0 && b.height >= it.size.height - 1 && b.width >= it.size.width - 1 } }
        rule.onAllNodes(hasClickAction()).fetchSemanticsNodes().visible().forEach { n ->
            val link = n.config.getOrNull(SemanticsProperties.Text) == null && n.parent?.config?.getOrNull(SemanticsProperties.Text) != null
            val touch = n.touchBoundsInRoot
            if (!link && (touch.width < 47.5f || touch.height < 47.5f)) small += "${words(n)} ${touch.width}x${touch.height}"
            if (!link && words(n) == null && n.config.getOrNull(SemanticsProperties.EditableText) == null) silent += "$n"
        }
        rule.onAllNodes(androidx.compose.ui.test.SemanticsMatcher.keyIsDefined(SemanticsActions.GetTextLayoutResult), useUnmergedTree = true).fetchSemanticsNodes().visible().forEach { n ->
            val got = mutableListOf<TextLayoutResult>()
            n.config[SemanticsActions.GetTextLayoutResult].action?.invoke(got)
            if (got.any { t -> (0 until t.lineCount).any { t.isLineEllipsized(it) || t.getLineRight(it) - t.getLineLeft(it) > n.size.width + 1.5f || t.getLineBottom(it) > n.size.height + 1.5f } })
                cut += words(n).orEmpty()
        }
        assertEquals("touch targets under 48 dp", emptyList<String>(), small)
        assertEquals("text cut off", emptyList<String>(), cut)
        assertEquals("buttons TalkBack cannot name", emptyList<String>(), silent)
    }

    private fun shows(text: String) = assertTrue(text, rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty())

    @Test fun notice() {
        rule.setContent { CompositionLocalProvider(LocalDensity provides Density(1f, font)) { ProtishrutiTheme { NoticeScreen(content) {} } } }
        check("00-notice"); shows("শুধু নমুনা (SPECIMEN)"); shows("আইনি তথ্য, আইনি পরামর্শ নয়")
    }
    @Test fun home() { draw("01-home", Screen.HOME) { HomeScreen(content, ServerState.WAKING, {}, {}, {}) }; shows("সার্ভার চালু হচ্ছে"); shows("R12"); shows("২.৬ গুণ") }
    @Test fun check() = draw("02-check", Screen.CHECK) { CheckScreen(content, CheckForm(content.samples[0].text, true), null, 0, Message("লেখা হয়েছে।"), false, live, CheckActions()) }
    @Test fun checking() { draw("03-checking", Screen.CHECK) { CheckScreen(content, CheckForm("ক"), Busy.CHECKING, 12, null, false, PublicConfig("mock"), CheckActions()) }; shows("১২ সেকেন্ড"); shows("বাতিল করুন"); shows("ভয়েস চালু নেই") }
    @Test fun result() {
        var asked = ""
        draw("04-result", Screen.RESULT) { ResultScreen(checkResult("check_mismatch"), content, names, "https://x", false, {}, { asked = it }, {}, {}, {}) }
        shows("৩টি গুরুতর অমিল"); shows("যা যাচাই করা যায়নি"); shows("আইনি পরামর্শ নয়")
        rule.onAllNodesWithText("এ নিয়ে প্রশ্ন করুন")[0].performClick()
        assertEquals("ভিসায় লেখা কাজ আর দালালের কথা না মিললে কী করব?", asked)
    }
    @Test fun resultWithoutFlags() {
        draw("05-result-none", Screen.RESULT) { ResultScreen(checkResult("check_no_flags"), content, names, "https://x", false, null, {}, {}, {}, {}) }
        shows("দেখানো কাগজে অমিল পাওয়া যায়নি"); shows("এর মানে চাকরিটি নিরাপদ, তা নয়")
        assertTrue("no listen button without a Bangla voice", rule.onAllNodesWithText("ফলাফল শুনুন").fetchSemanticsNodes().isEmpty())
    }
    @Test fun ask() = draw("06-ask", Screen.ASK) { ask(null) }
    @Test fun askFact() { draw("07-ask-fact", Screen.ASK) { ask("ask_fact") }; shows("২,৯৯,২২০ টাকা বেশি"); shows("সরকারি তালিকা") }
    @Test fun askExtractive() = draw("08-ask-sourced", Screen.ASK) { ask("ask_extractive") }
    @Test fun askNoMatch() { draw("09-ask-none", Screen.ASK) { ask("ask_no_match") }; shows("তথ্যভান্ডারে নেই") }
    @Test fun rights() { draw("10-rights", Screen.RIGHTS) { RightsScreen(content, legalNow, {}, {}) }; shows("ধারা ৩১"); shows("আইনি পর্যালোচনা চলছে") }
    @Test fun fees() {
        draw("11-fees", Screen.FEES) { FeesScreen(content, legalNow) {} }
        rule.onNodeWithText("৪ লাখ").performClick()
        check("12-fees-over"); shows("সীমার চেয়ে ২,৩৫,০০০ টাকা বেশি (২.৪ গুণ)"); shows("শূন্য টাকা")
    }
    @Test fun feesForAWoman() {
        draw("19-fees-woman", Screen.FEES) { FeesScreen(content, legalNow) {} }
        rule.onNodeWithText("৪ লাখ").performClick()
        rule.onNodeWithText("পুরুষ").performClick()
        rule.onNodeWithText("নারী, অন্য কাজে").performClick()
        rule.waitForIdle()
        shows("সরকারি সীমা পাওয়া যায়নি")
        assertTrue("no amount without a cap", rule.onAllNodesWithText("সীমার চেয়ে", substring = true).fetchSemanticsNodes().isEmpty())
    }
    @Test fun complaint() {
        var sent = emptyList<Pair<String, String>>()
        draw("20-complaint", Screen.COMPLAINT) { ComplaintScreen(legalNow, DraftSource("abc", "SA", listOf(450000.0)), { sent = it }, {}, { _, _ -> deadline }, {}) }
        rule.onAllNodesWithText("জানা নেই")[2].performClick() // how it was paid
        rule.onNodeWithText("নগদ").performClick()
        rule.waitForIdle()
        shows("নগদ টাকা দেওয়া হয়েছে"); shows("২০১৭ সালের সরকারি আদেশে")
        rule.onNodeWithText("খসড়া তৈরি করুন").performClick()
        assertEquals("abc", sent.toMap()["record_id"])
        assertEquals(listOf("৪,৫০,০০০", "cash", "SA"), listOf("amount", "method", "country").map { sent.toMap()[it] })
    }
    @Test fun deadlines() { draw("21-deadline", Screen.COMPLAINT) { DeadlineDays(deadline) { _, _ -> } }; shows("৭ ফেব্রুয়ারি ২০২৭ (আনুমানিক)"); shows("৭ মে ২০২৭") }
    @Test fun consent() {
        rule.setContent { ProtishrutiTheme { ConsentDialog(com.protishruti.app.data.BUNDLED_CONSENT, {}, {}) } }
        rule.waitForIdle(); shows("আমার বয়স ১৮ বা তার বেশি"); shows("রাজি নই")
    }
    @Test fun feesOffline() { draw("13-fees-offline", Screen.FEES) { FeesScreen(content, null) {} }; shows("একবার ইন্টারনেট লাগবে") }
    @Test fun help() { draw("14-help", Screen.HELP) { HelpScreen(content) {} }; listOf("১৬১৩৫", "+৮৮০ ৯৬১০ ১০২০৩০", "১৬৬৯৯", "৯৯৯", "চার মাস", "অভিযোগের খসড়া বানান").forEach(::shows) }
    @Test fun channels() { draw("15-channels", Screen.CHANNELS) { ChannelsScreen(content, live) }; shows("পরীক্ষামূলক পর্যায়"); shows("imo") }
    @Test fun safety() = draw("16-safety", Screen.SAFETY) { SafetyScreen(content, live, ServerState.READY, "https://x", "0.1.0") }
    @Test fun history() { draw("17-history", Screen.HISTORY) { HistoryScreen(listOf(HistoryEntry("2a32d80ccb69", 1_798_000_000_000, 3, 1, 0), HistoryEntry("3a32d80ccb69", 1_797_000_000_000, 0, 0, 0)), {}, {}, {}, {}) }; shows("এর মানে চাকরিটি নিরাপদ, তা নয়") }
    @Test fun shared() = draw("18-shared", Screen.SHARED) { SharedScreen(Inbox(listOf(SharedItem("বেতন ৩৫ হাজার"),
        SharedItem(file = com.protishruti.app.data.Attachment("a", "/none.jpg", com.protishruti.app.data.FileKind.IMAGE, "ছবি")),
        SharedItem(file = com.protishruti.app.data.Attachment("b", "/none.ogg", com.protishruti.app.data.FileKind.AUDIO, "ভয়েস নোট"))), listOf("ফাইলটি খোলা যায়নি।")), false, false, { _, _ -> }, {}, {}, {}) }

    @Test fun askLaw() {
        draw("22-ask-law", Screen.ASK) { ask("ask_law") }
        shows("আইনের লেখা, হুবহু"); shows("সরকারি পাতা সর্বশেষ যাচাই")
        rule.onAllNodesWithText("ধারা ৩৩", substring = true)[0].performClick()
        rule.waitForIdle(); check("22b-ask-law-open")
        assertTrue(rule.onAllNodesWithText("সরকারি আইনের পাতা").fetchSemanticsNodes().isNotEmpty())
    }
    @Test fun everyone() {
        draw("23-everyone", Screen.EVERYONE) { EveryoneScreen(content, questions, false, {}, {}, {}) }
        rule.onNodeWithText("সৌদি যেতে সরকারি খরচ কত?").performClick()
        rule.waitForIdle(); check("23b-everyone-open")
        shows("নমুনা প্রশ্ন: আমাদের বানানো, কোনো কর্মীর পাঠানো নয়; মানুষের অনুমোদন এখনো বাকি"); shows("১,৬৫,০০০"); shows("উত্তরের তারিখ"); shows("শুনুন")
    }
    @Test fun everyoneOffline() { draw("24-everyone-offline", Screen.EVERYONE) { EveryoneScreen(content, null, false, null, {}, {}) }; shows("একবার ইন্টারনেট লাগবে") }
    @Test fun shareAQuestion() {
        val sent = mutableListOf<String>()
        draw("25-share", Screen.ASK) { androidx.compose.foundation.layout.Column { ShareQuestion("দালাল ০১৭ টাকা নিয়েছে", { "দালাল টাকা নিয়েছে" }, { sent += it; "জমা হয়েছে" }) } }
        rule.onNodeWithText("সবার জন্য জমা দিন").performClick()
        rule.waitForIdle(); shows("ঠিক এই লেখাটুকু জমা হবে"); shows("দালাল টাকা নিয়েছে"); check("25b-share-open")
        assertTrue("nothing is sent before the worker agrees", sent.isEmpty())
        rule.onNodeWithText("জমা দিন").performClick()
        rule.waitForIdle(); assertEquals(listOf("দালাল টাকা নিয়েছে"), sent); shows("জমা হয়েছে")
    }
    @Test fun aWaitingChangeIsShownBesideTheFee() {
        val changed = legalNow.copy(official = com.protishruti.app.data.OfficialNotes(com.protishruti.app.data.OfficialNote("২৫ ডিসেম্বর ২০২৬", changed = true, changeBn = "এই তথ্যে পরিবর্তন এসেছে")))
        draw("26-fees-changed", Screen.FEES) { FeesScreen(content, changed, false, {}) {} }
        shows("এই তথ্যে পরিবর্তন এসেছে"); shows("শুনুন")
    }
    @Test fun checkLinks() {
        draw("27-rights-links", Screen.RIGHTS) { RightsScreen(content, legalNow, {}, {}) }
        listOf("সৌদি আরব", "সংযুক্ত আরব আমিরাত", "কাতার", "সিঙ্গাপুর", "নম্বর শুধু ওই সরকারি পাতাতেই দেবেন").forEach(::shows)
    }

    @Composable private fun ask(name: String?) =
        AskScreen(content, "", null, null, name?.let(::answer), topics, true, names, false, null, {}, {}, {}, {}, {}, {})
}
