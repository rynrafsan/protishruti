package com.protishruti.app.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import com.protishruti.app.Asking
import com.protishruti.app.Message
import com.protishruti.app.data.Answer
import com.protishruti.app.data.AnswerSource
import com.protishruti.app.data.Content
import com.protishruti.app.data.Topic
import com.protishruti.app.data.answerShareText
import com.protishruti.app.data.bn
import com.protishruti.app.data.confidenceWords
import com.protishruti.app.data.host
import com.protishruti.app.data.matchWords
import com.protishruti.app.data.modeWords
import com.protishruti.app.data.money
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun AskScreen(
    content: Content, question: String, busy: Asking?, message: Message?, answer: Answer?, topics: List<Topic>, voiceOn: Boolean,
    countryNames: Map<String, String>, speaking: Boolean, onSpeak: ((String) -> Unit)?,
    onType: (String) -> Unit, onAsk: (String) -> Unit, onRecord: () -> Unit, onStop: () -> Unit, onRefused: () -> Unit, onCancel: () -> Unit,
    onRetry: () -> Unit = {}, onEveryone: (() -> Unit)? = null, preview: suspend (String) -> String = { it }, onShare: (suspend (String) -> String)? = null,
) {
    val list = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val focus = LocalFocusManager.current
    val record = rememberMicrophone(onRecord, onRefused)
    var topic by rememberSaveable { mutableIntStateOf(0) }
    var marked by remember(answer) { mutableIntStateOf(0) }
    val ask = { q: String -> focus.clearFocus(); onAsk(q) }

    var shown by rememberSaveable { mutableIntStateOf(0) } // jump to an answer once, not on every visit or rotation
    LaunchedEffect(answer) {
        val key = answer?.hashCode() ?: 0
        if (answer != null && key != shown) list.animateScrollToItem(ANSWER)
        shown = key
    }
    LaunchedEffect(marked) { if (marked > 0) { delay(2000); marked = 0 } }

    Page(list) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.ask.title); Body(content.ask.text, Ink.muted) }
        }
        item {
            Card {
                OutlinedTextField(question, onType, Modifier.fillMaxWidth(), enabled = busy == null, minLines = 2, textStyle = MaterialTheme.typography.bodyLarge,
                    label = { Text("আপনার প্রশ্ন") }, placeholder = { Text("যেমন: কাতার যেতে ৪ লাখ টাকা দিয়েছি, বেশি হয়েছে?", color = Ink.muted) },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions { ask(question) })
                if (voiceOn) {
                    if (busy == Asking.RECORDING) Act(Icons.Stop, "থামান", onStop, Modifier.fillMaxWidth(), Look.GOLD)
                    else Act(Icons.Mic, "প্রশ্নটি বলুন", record, Modifier.fillMaxWidth(), enabled = busy == null)
                }
                Act(Icons.Ask, "জিজ্ঞেস করুন", { ask(question) }, Modifier.fillMaxWidth(), Look.MAIN, busy == null)
                MessageLine(message)
                if (busy == Asking.LISTENING) Working("শুনে লেখা হচ্ছে…", null, onCancel)
                if (busy == Asking.SEARCHING) Working("যাচাই করা সূত্র খোঁজা হচ্ছে…", null, onCancel)
            }
        }
        // the answer is item ANSWER, and its sources follow it one by one so that [n] can scroll to them
        answer?.let { a ->
            item { AnswerCard(a, countryNames, speaking, onSpeak, onShare?.let { send -> { ShareQuestion(a.question, preview, send) } }) { n ->
                val at = a.sources.indexOfFirst { it.n == n }
                if (at >= 0) { marked = n; scope.launch { list.animateScrollToItem(ANSWER + 2 + at) } }
            } }
            if (a.sources.isNotEmpty()) item { Heading("যে সূত্র থেকে উত্তর", small = true) }
            a.sources.forEach { s -> item { SourceCard(s, a.highlights[s.id].orEmpty(), marked == s.n) } }
            val laws = if (a.mode == "law") a.law.drop(1) else a.law // the first one is already the answer
            if (laws.isNotEmpty()) item {
                Card {
                    Heading("আইনের লেখা, হুবহু", small = true)
                    laws.first().act?.let { Small(it) }
                    laws.forEach { l -> Foldable("ধারা ${l.sectionBn}: ${l.title}") { Body(l.text); WebLink("সরকারি আইনের পাতা", l.url) } }
                }
            }
            if (a.related.isNotEmpty()) item {
                Card { Heading("আরও জানতে", small = true); a.related.forEach { q -> QuestionChip(q) { ask(q) } } }
            }
            item { Card { Foldable("কীভাবে খুঁজে পাওয়া গেল") { Retrieval(a) } } }
        }
        onEveryone?.let { item { LinkRow(Icons.Chat, content.everyone.title, "অন্যদের প্রশ্ন, উত্তর আর সূত্র", it) } }
        item {
            Card {
                Heading("বিষয় বেছে নিন", small = true)
                if (topics.isEmpty()) {
                    Small("সার্ভারের সাথে যুক্ত হলে বিষয়গুলো এখানে আসবে।")
                    Act(Icons.Refresh, "আবার চেষ্টা করুন", onRetry)
                }
                Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
                    topics.forEachIndexed { i, t -> FilterChip(i == topic, { topic = i }, { Text(t.label, Modifier.padding(vertical = 8.dp), style = MaterialTheme.typography.labelMedium) }) }
                }
                topics.getOrNull(topic)?.let { t ->
                    t.questions.forEach { q -> QuestionChip(q) { ask(q) } }
                    Small("${bn(t.sections.size)}টি অংশ · ${bn(t.sources.size)}টি সূত্র: ${t.sources.map(::host).distinct().joinToString(", ")}")
                }
            }
        }
        item {
            Card {
                Foldable(content.ask.howTitle) {
                    content.ask.how.forEachIndexed { i, step -> Body("${bn(i + 1)}. $step") }
                    content.ask.stats.forEach { Body("${it.value} ${it.label}") }
                    Small(content.ask.fine)
                }
            }
        }
        item { PrototypeNotice(content.notice) }
    }
}

private const val ANSWER = 2

@Composable
private fun AnswerCard(a: Answer, names: Map<String, String>, speaking: Boolean, onSpeak: ((String) -> Unit)?,
                       share: (@Composable () -> Unit)?, onCite: (Int) -> Unit) {
    val context = LocalContext.current
    val (label, level) = confidenceWords(a)
    val color = when (level) { "high" -> Ink.green; "medium" -> Ink.violet; else -> Ink.red }
    Card(Color.White, color) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(if (level == "high") Icons.File else Icons.Info, null, Modifier.size(20.dp), color)
            Text(label, Modifier.padding(start = 8.dp), color, style = MaterialTheme.typography.titleSmall)
        }
        Text(a.question, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge)
        val understood = listOfNotNull(a.understood.country?.let { "দেশ: ${names[it] ?: if (it == "SG") "সিঙ্গাপুর" else it}" },
            a.understood.paidBdt?.let { "আপনার দেওয়া টাকা: ${money(it)}" }, matchWords(a))
        if (understood.isNotEmpty()) Small(understood.joinToString(" · "))
        Text(cited(a.answer, a.sources.map { it.n }.toSet(), onCite), style = MaterialTheme.typography.bodyLarge)
        a.compare?.let { c ->
            val max = maxOf(c.capBdt, c.paidBdt)
            AmountBar("সরকারি সীমা", c.capBdt, max, Ink.gold)
            AmountBar("আপনি দিয়েছেন", c.paidBdt, max, if (c.paidBdt > c.capBdt) Ink.red else Ink.green)
            c.overBdt?.takeIf { it > 0 }?.let { Title("সীমার চেয়ে ${money(it)} টাকা বেশি", Ink.red) }
        }
        a.table?.let { rows ->
            val max = rows.maxOfOrNull { it.capBdt } ?: 0.0
            rows.forEach { AmountBar(it.country, it.capBdt, max, Ink.gold) }
        }
        Small(modeWords(a))
        a.note?.let { Small(it) }
        OfficialLine(a.official)
        a.actions.forEach { action ->
            val text = listOfNotNull(action.label, action.note).joinToString(" · ")
            Act(if (action.href.startsWith("tel:")) Icons.Phone else Icons.Link, text, { context.follow(action.href) }, Modifier.fillMaxWidth(), Look.GOLD)
        }
        onSpeak?.let { Act(if (speaking) Icons.Stop else Icons.Speaker, if (speaking) "থামান" else "উত্তরটি শুনুন", { it(a.answer) }, Modifier.fillMaxWidth()) }
        Act(Icons.Share, "পরিবারকে পাঠান", { context.shareText(answerShareText(a)) }, Modifier.fillMaxWidth())
        Act(Icons.Copy, "কপি করুন", { context.copy("উত্তর", answerShareText(a)) }, Modifier.fillMaxWidth())
        share?.invoke()
    }
}

private val CITE = Regex("""\[(\d+)]""")

/** Turns [n] into a tappable number when that source exists. */
fun cited(text: String, known: Set<Int>, onCite: (Int) -> Unit): AnnotatedString = buildAnnotatedString {
    var at = 0
    for (m in CITE.findAll(text)) {
        val n = m.groupValues[1].toIntOrNull()
        append(text.substring(at, m.range.first))
        if (n != null && n in known) {
            withLink(LinkAnnotation.Clickable("source", TextLinkStyles(SpanStyle(Ink.green, fontWeight = FontWeight.Bold, background = Ink.paper))) { onCite(n) }) {
                append("[সূত্র ${bn(n)}]")
            }
        } else append(bn(m.value))
        at = m.range.last + 1
    }
    append(text.substring(at))
}

/** The sentences the answer rests on are marked in the source text. */
fun highlighted(text: String, marks: List<String>): AnnotatedString = buildAnnotatedString {
    val ranges = marks.filter { it.isNotBlank() }.mapNotNull { m -> text.indexOf(m).takeIf { it >= 0 }?.let { it to it + m.length } }.sortedBy { it.first }
    var at = 0
    for ((start, end) in ranges) {
        if (start < at) continue
        append(text.substring(at, start))
        withStyle(SpanStyle(background = Color(0xFFF3E6BE))) { append(text.substring(start, end)) }
        at = end
    }
    append(text.substring(at))
}

@Composable
private fun SourceCard(s: AnswerSource, marks: List<String>, active: Boolean) = Card(if (active) Color(0xFFF3E6BE) else Ink.sheet, if (active) Ink.gold else Ink.line) {
    Row {
        Number(bn(s.n))
        Column(Modifier.padding(start = 12.dp)) { Title(s.section.orEmpty()); s.title?.let { Small(it) }; s.label?.takeIf { it.isNotBlank() }?.let { Small(it, Ink.violet) } }
    }
    Text(highlighted(s.text, marks), style = MaterialTheme.typography.bodyMedium)
    s.source?.takeIf { it.isNotBlank() }?.let { WebLink("মূল সূত্র: ${host(it)}", it) }
}

@Composable
private fun Retrieval(a: Answer) {
    Labelled("উত্তরের ধরন", a.mode + if (a.grounding != null) " · সংখ্যা যাচাই: পাস" else "")
    Labelled("যে প্রশ্ন খোঁজা হলো", "${a.question} (ফোন, পাসপোর্ট, NID নম্বর ঢাকা থাকে)")
    Labelled("যোগ করা খোঁজার শব্দ", a.understood.addedTerms.joinToString(", ").ifEmpty { "—" })
    a.ms?.let { Labelled("সময়", "${bn(it.toInt())} মিলিসেকেন্ড") }
    a.sources.forEach { s ->
        Small("[${s.n}] ${s.id} · BM25 ${s.bm25 ?: "সরাসরি"} · cosine ${s.cosine ?: "—"} · শব্দ মিল ${s.coverage ?: "—"} · RRF ${s.score ?: "—"}")
    }
}
