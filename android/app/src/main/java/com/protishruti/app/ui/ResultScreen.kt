package com.protishruti.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import com.protishruti.app.data.CheckResult
import com.protishruti.app.data.Content
import com.protishruti.app.data.Flag
import com.protishruti.app.data.askForFlag
import com.protishruti.app.data.bn
import com.protishruti.app.data.explanation
import com.protishruti.app.data.notCheckedWords
import com.protishruti.app.data.resultShareText
import com.protishruti.app.data.severityWord
import com.protishruti.app.data.verdict

fun severityColor(severity: String?): Color = when (severity) {
    "critical" -> Ink.red
    "warning" -> Ink.violet
    "info" -> Ink.green
    else -> Ink.text // no flags is not good news, so it is not green
}

fun severityIcon(severity: String?): ImageVector = when (severity) {
    "critical" -> Icons.Critical
    "warning" -> Icons.Warning
    else -> Icons.Info // never a tick: "nothing found" is not "all clear"
}

/** Null [onSpeak] hides the listen button. */
@Composable
fun ResultScreen(
    r: CheckResult, content: Content, countryNames: Map<String, String>, baseUrl: String, speaking: Boolean, onSpeak: ((String) -> Unit)?,
    onAsk: (String) -> Unit, onHelp: () -> Unit, onRecord: (String) -> Unit, onAgain: () -> Unit,
    recordDays: Double? = null, onErase: (suspend (String) -> Boolean)? = null, onComplaint: (() -> Unit)? = null,
) {
    val context = LocalContext.current
    var sharing by rememberSaveable { mutableStateOf(false) }
    val v = verdict(r.flags)
    Page {
        item {
            Card(border = severityColor(v.severity)) {
                Row {
                    Icon(severityIcon(v.severity), null, Modifier.size(34.dp), severityColor(v.severity))
                    Column(Modifier.padding(start = 12.dp), Arrangement.spacedBy(6.dp)) {
                        Text(v.title, Modifier.semantics { heading() }, severityColor(v.severity), style = MaterialTheme.typography.headlineMedium)
                        Body(v.text)
                    }
                }
                listOf("critical", "warning", "info").forEach { s ->
                    val n = r.flags.count { it.severity == s }
                    if (n > 0) SeverityTag(s, "${bn(n)}টি ${severityWord(s)}")
                }
                onSpeak?.let {
                    Act(if (speaking) Icons.Stop else Icons.Speaker, if (speaking) "থামান" else "ফলাফল শুনুন",
                        { it(listOf(v.title + "।", v.text, r.explanation()).joinToString("\n")) }, Modifier.fillMaxWidth())
                }
                Act(Icons.Share, "পরিবারকে পাঠান", { sharing = true }, Modifier.fillMaxWidth())
            }
        }
        item { PrototypeNotice(content.notice) }
        r.transcript?.takeIf { it.isNotBlank() }?.let {
            item { Card { Heading("যা শোনা বা পড়া হয়েছে", small = true); Body(it) } }
        }
        r.flags.forEach { flag ->
            item { FlagCard(flag, askForFlag(flag, r.promise, countryNames), onAsk) }
        }
        item {
            Card(border = Ink.text) {
                Heading("যা যাচাই করা যায়নি", small = true)
                r.notChecked.forEach { Bullet(notCheckedWords(it)) }
            }
        }
        item { Card { Heading("সহজ ভাষায়", small = true); Body(r.explanation()) } }
        item {
            Card {
                Heading("সাহায্য দরকার?", small = true)
                HelpNumbers()
                Act(Icons.Help, "বের হওয়ার পথ দেখুন", onHelp, Modifier.fillMaxWidth())
            }
        }
        r.recordId?.let { id ->
            item {
                Card(border = Ink.gold) {
                    Heading("প্রতিশ্রুতি রেকর্ড", small = true)
                    Labelled("রেকর্ড আইডি", id)
                    r.recordHash?.let {
                        Small("SHA-256")
                        Text(it, color = Ink.muted, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall)
                    }
                    Act(Icons.Print, "রেকর্ড খুলুন, PDF করে রাখুন", { onRecord(id) }, Modifier.fillMaxWidth(), Look.MAIN)
                    r.recordHash?.let { Act(Icons.Copy, "হ্যাশ কপি করুন", { context.copy("SHA-256", it) }, Modifier.fillMaxWidth()) }
                    Small("পরীক্ষামূলক সার্ভার রেকর্ড মুছে ফেলতে পারে, তাই এখনই PDF করে রাখুন।")
                    recordDays?.let { Small("রেকর্ডটি ${bn(it.toInt())} দিন পর নিজে থেকেই মুছে যাবে।") }
                    onComplaint?.let { Act(Icons.Write, "অভিযোগের খসড়া বানান", it, Modifier.fillMaxWidth(), Look.MAIN) }
                    onErase?.let { EraseRecord(id, it) }
                }
            }
        }
        item { Act(Icons.Refresh, "আরেকটি যাচাই", onAgain, Modifier.fillMaxWidth()) }
    }
    if (sharing) ShareDialog(r, baseUrl) { sharing = false }
}

@Composable
private fun SeverityTag(severity: String, text: String) = Row(verticalAlignment = Alignment.CenterVertically) {
    Icon(severityIcon(severity), null, Modifier.size(20.dp), severityColor(severity))
    Text(text, Modifier.padding(start = 8.dp), severityColor(severity), style = MaterialTheme.typography.titleSmall)
}

@Composable
private fun FlagCard(flag: Flag, question: String?, onAsk: (String) -> Unit) = Card(Color.White, severityColor(flag.severity)) {
    SeverityTag(flag.severity, "${severityWord(flag.severity)} · ${flag.ruleId}")
    Text(flag.titleBn, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge)
    flag.titleEn?.let { Small(it) }
    if (flag.promised != null || flag.found != null) {
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(Ink.paper).padding(12.dp), Arrangement.spacedBy(6.dp)) {
            flag.promised?.let { Labelled("যা বলা হয়েছিল", it) }
            flag.found?.let { Labelled("যা পাওয়া গেছে", it) }
        }
    }
    flag.lawBn?.let { Labelled("আইন কী বলে", it) }
    flag.actionBn?.let { Labelled("এখন যা করবেন", it) }
    flag.source?.let { Labelled("সূত্র", it, Ink.muted) }
    val links = flag.refs.filter { !it.section.isNullOrBlank() }
    if (links.isNotEmpty()) {
        Small("যাচাই করা সূত্র")
        links.forEach { ref -> if (ref.source != null) WebLink(ref.section!!, ref.source) else Body(ref.section!!) }
    }
    question?.let { Act(Icons.Ask, "এ নিয়ে প্রশ্ন করুন", { onAsk(it) }, Modifier.fillMaxWidth()) }
}

@Composable
fun Bullet(text: String) = Row { Body("•"); Column(Modifier.padding(start = 10.dp)) { Body(text) } }

/** Shows exactly what will be sent. The record link is off until the worker turns it on. */
@Composable
private fun ShareDialog(r: CheckResult, baseUrl: String, onClose: () -> Unit) {
    val context = LocalContext.current
    var link by rememberSaveable { mutableStateOf(false) }
    val text = resultShareText(r, r.recordId?.takeIf { link }?.let { "$baseUrl/api/records/$it" })
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text("পরিবারকে পাঠান") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(12.dp)) {
                if (r.recordId != null) {
                    Row(Modifier.fillMaxWidth().toggleable(link, role = Role.Switch) { link = it }.heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("রেকর্ডের লিংকও দিন", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                        Switch(link, null)
                    }
                    if (link) Small("সাবধান: এই লিংক যার হাতে যাবে, সে-ই পুরো রেকর্ড খুলতে পারবে।", Ink.red)
                }
                Small("যা পাঠানো হবে:")
                Text(text, Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(Ink.paper).padding(12.dp), style = MaterialTheme.typography.bodySmall)
            }
        },
        confirmButton = { Act(Icons.Share, "পাঠান", { onClose(); context.shareText(text) }, look = Look.MAIN) },
        dismissButton = { Act(Icons.Close, "বন্ধ করুন", onClose) },
    )
}
