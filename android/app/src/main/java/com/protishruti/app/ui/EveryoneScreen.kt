package com.protishruti.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.protishruti.app.Message
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.Content
import com.protishruti.app.data.Problem
import com.protishruti.app.data.PublicQuestion
import com.protishruti.app.data.PublicQuestions
import com.protishruti.app.data.bn
import com.protishruti.app.data.host
import com.protishruti.app.data.words
import kotlinx.coroutines.launch
import java.text.Normalizer

/** Questions a person approved, and our labelled samples. No replies, likes or contacts. */
@Composable
fun EveryoneScreen(content: Content, all: PublicQuestions?, speaking: Boolean, onSpeak: ((String) -> Unit)?, onAsk: () -> Unit, onRetry: () -> Unit) {
    var find by rememberSaveable { mutableStateOf("") }
    val want = plain(find)
    val topics = all?.topics.orEmpty().map { t -> t.copy(items = t.items.filter { want.isEmpty() || want in plain("${it.question} ${it.answer}") }) }.filter { it.items.isNotEmpty() }
    Page {
        item { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.everyone.title); Body(content.everyone.text, Ink.muted) } }
        item { Act(Icons.Ask, "নিজের প্রশ্ন করুন", onAsk, Modifier.fillMaxWidth()) }
        if (all == null) {
            item { Card { Body("প্রশ্নগুলো আনতে একবার ইন্টারনেট লাগবে।"); Act(Icons.Refresh, "আবার চেষ্টা করুন", onRetry) } }
            return@Page
        }
        item {
            OutlinedTextField(find, { find = it.take(60) }, Modifier.fillMaxWidth(), singleLine = true, textStyle = MaterialTheme.typography.bodyLarge,
                label = { Text("প্রশ্ন খুঁজুন") }, placeholder = { Text("যেমন: লাইসেন্স", color = Ink.muted) })
        }
        if (topics.isEmpty()) item { Body("এই শব্দে কোনো প্রশ্ন নেই। নিজে প্রশ্ন করুন।") }
        topics.forEach { t ->
            item { Heading(t.label, small = true) }
            t.items.forEach { q -> item(q.id) { Card { Foldable(q.question) { PublicAnswer(q, all, speaking, onSpeak) } } } }
        }
    }
}

private fun plain(s: String) = Normalizer.normalize(s.trim(), Normalizer.Form.NFC).lowercase()

@Composable
private fun PublicAnswer(q: PublicQuestion, all: PublicQuestions, speaking: Boolean, onSpeak: ((String) -> Unit)?) {
    if (q.sample) Small("${all.sampleLabel}: আমাদের বানানো, কোনো কর্মীর পাঠানো নয়; মানুষের অনুমোদন এখনো বাকি", Ink.violet)
    Body(bn(q.answer))
    Small("${all.disclaimer} উত্তরের তারিখ: ${q.answeredBn}")
    q.sources.forEach { s ->
        WebLink("[${bn(s.n)}] ${s.section.ifBlank { s.title }} (${host(s.url)})", s.url)
        if (s.label.isNotBlank()) Small(s.label, Ink.violet)
    }
    OfficialLine(q.official)
    Listen(speaking, onSpeak) { q.answer }
}

/** Shows exactly what would be sent, then sends it. Nothing leaves the phone before "জমা দিন" except for masking. */
@Composable
fun ShareQuestion(question: String, preview: suspend (String) -> String, send: suspend (String) -> String) {
    var text by rememberSaveable(question) { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var message by remember(question) { mutableStateOf<Message?>(null) }
    val scope = rememberCoroutineScope()
    fun run(step: suspend () -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            try { step() } catch (e: ApiException) {
                message = Message(if (e.problem == Problem.BAD_INPUT) "প্রশ্নটি নেওয়া গেল না। ৮ থেকে ৩০০ অক্ষরের মধ্যে লিখুন, বা পরে আবার দিন।" else e.problem.words(), true)
            } finally { busy = false }
        }
    }
    val now = text
    if (now == null) Act(Icons.Share, "সবার জন্য জমা দিন", { message = null; run { text = preview(question) } }, Modifier.fillMaxWidth(), enabled = !busy)
    else Card(border = Ink.gold) {
        Title("ঠিক এই লেখাটুকু জমা হবে:")
        OutlinedTextField(now, { text = it.take(300) }, Modifier.fillMaxWidth(), enabled = !busy, textStyle = MaterialTheme.typography.bodyLarge)
        Body("আপনার নাম বা পরিচয় নেওয়া হয় না। কোনো মানুষ বা কোম্পানির নাম লিখবেন না। একজন মানুষ দেখে অনুমোদন দিলে তবেই সবাই দেখবে।")
        Small("কে দিয়েছেন তা আমরা রাখি না, তাই জমা দেওয়ার পর আপনার প্রশ্ন আলাদা করে খুঁজে মুছতে পারব না।")
        Act(Icons.Next, "জমা দিন", { run { message = Message(send(now)); text = null } }, Modifier.fillMaxWidth(), Look.MAIN, !busy)
        Act(Icons.Close, "থাক", { text = null }, Modifier.fillMaxWidth(), enabled = !busy)
    }
    MessageLine(message)
}
