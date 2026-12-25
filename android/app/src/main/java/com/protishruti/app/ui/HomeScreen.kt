package com.protishruti.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.protishruti.app.Screen
import com.protishruti.app.ServerState
import com.protishruti.app.data.Content

@Composable
fun HomeScreen(content: Content, server: ServerState, onRetry: () -> Unit, open: (Screen) -> Unit, onLastResult: (() -> Unit)? = null,
               onComplaint: (() -> Unit)? = null, onEveryone: (() -> Unit)? = null) = Page {
    item {
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Ink.darkGreen).padding(20.dp), Arrangement.spacedBy(14.dp)) {
            Text(content.hero.title, Modifier.semantics { heading() }, Color.White, style = MaterialTheme.typography.displaySmall)
            Body(content.hero.lede, Ink.onDark)
            Act(Icons.Check, "এখনই যাচাই করুন", { open(Screen.CHECK) }, Modifier.fillMaxWidth(), Look.GOLD)
        }
    }
    item { ServerLine(server, onRetry) }
    onLastResult?.let { item { LinkRow(Icons.File, "শেষ ফলাফল দেখুন", "এইমাত্র করা যাচাইয়ের ফলাফল", it) } }
    item { LinkRow(Icons.Ask, "প্রশ্ন করুন", "নিজের ভাষায় লিখুন বা বলুন") { open(Screen.ASK) } }
    onEveryone?.let { item { LinkRow(Icons.Chat, content.everyone.title, "অন্যদের প্রশ্ন, উত্তর আর সূত্র", it) } }
    item { LinkRow(Icons.Money, "খরচের হিসাব", content.fees.title) { open(Screen.FEES) } }
    item { LinkRow(Icons.Help, "বের হওয়ার পথ", "১৬১৩৫, ১৬৬৯৯, ৯৯৯ আর ধাপে ধাপে কী করবেন") { open(Screen.HELP) } }
    onComplaint?.let { item { LinkRow(Icons.Write, "অভিযোগের খসড়া", "নিজে জমা দেওয়ার জন্য বাংলা অভিযোগ বানান", it) } }
    item { LinkRow(Icons.History, "আগের যাচাই", "রেকর্ড খুলুন বা PDF করে রাখুন") { open(Screen.HISTORY) } }
    item { LinkRow(Icons.Chat, "WhatsApp ও imo", "অন্য অ্যাপ থেকে বার্তা বা ছবি পাঠান") { open(Screen.CHANNELS) } }
    item { LinkRow(Icons.Shield, "নিরাপত্তা ও পরিচিতি", content.safety.title) { open(Screen.SAFETY) } }
    item { PrototypeNotice(content.notice) }

    item {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.journey.title); Body(content.journey.text, Ink.muted) }
    }
    content.journey.stages.forEach { stage ->
        item {
            Card {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Number(stage.n)
                    Column(Modifier.padding(start = 12.dp)) { Heading(stage.name, small = true); Small(stage.`when`) }
                }
                stage.rules.forEach { RuleRow(it.id, it.text) }
            }
        }
    }

    item { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.why.title); Body(content.why.text, Ink.muted) } }
    item {
        Card {
            Heading(content.gap.title, small = true)
            Small(content.gap.text)
            val max = content.gap.rows.maxOf { it.paid }.toDouble()
            content.gap.rows.forEach { row ->
                Row(Modifier.padding(top = 6.dp)) {
                    Text(row.country, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                    Text("${row.times.removeSuffix("×")} গুণ", color = Ink.red, style = MaterialTheme.typography.titleMedium)
                }
                AmountBar(content.gap.capLabel, row.cap.toDouble(), max, Ink.gold)
                AmountBar(content.gap.paidLabel.substringBefore(" ("), row.paid.toDouble(), max, Ink.red)
            }
            Small(content.gap.source)
            content.gap.links.forEach { WebLink(it.title, it.url) }
        }
    }
    content.why.rows.forEach { row ->
        item {
            Card {
                Title(row.what)
                Labelled("একা করলে", row.alone, Ink.muted)
                Labelled("প্রতিশ্রুতিতে", row.with, Ink.text)
            }
        }
    }
}

@Composable
fun RuleRow(id: String, text: String) = Row {
    Text(id, Modifier.padding(end = 10.dp), Ink.muted, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodySmall)
    Body(text)
}

@Composable
fun Labelled(label: String, text: String, color: Color = Ink.text) = Column { Small(label); Body(text, color) }

@Composable
fun ServerLine(state: ServerState, onRetry: () -> Unit) {
    when (state) {
        ServerState.READY, ServerState.CONNECTING -> Unit
        ServerState.WAKING -> Working("সার্ভার চালু হচ্ছে…", "এক মিনিট পর্যন্ত লাগতে পারে। এর মধ্যে লেখা, অধিকার আর সাহায্যের অংশ ব্যবহার করা যায়।", null)
        ServerState.UNREACHABLE -> Card(border = Ink.red) {
            Title("সার্ভারে পৌঁছানো যাচ্ছে না")
            Small("ইন্টারনেট ছাড়াও অধিকার আর সাহায্যের অংশ দেখা যায়।")
            Act(Icons.Refresh, "আবার চেষ্টা করুন", onRetry)
        }
    }
}
