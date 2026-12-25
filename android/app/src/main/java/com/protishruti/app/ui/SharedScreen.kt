package com.protishruti.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.Icon
import androidx.compose.material3.RadioButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.protishruti.app.Inbox
import com.protishruti.app.Message
import com.protishruti.app.SharedItem
import com.protishruti.app.data.FileKind
import com.protishruti.app.data.bn

/** What another app sent, before anything is done with it. */
@Composable
fun SharedScreen(
    inbox: Inbox, receiving: Boolean, checking: Boolean, onPayslip: (String, Boolean) -> Unit, onRemove: (String) -> Unit, onAdd: () -> Unit, onDiscard: () -> Unit,
) = Page {
    item {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Heading("অন্য অ্যাপ থেকে যা এসেছে")
            Body("দেখে নিন। এখনো কিছুই ফোনের বাইরে পাঠানো হয়নি।", Ink.muted)
        }
    }
    if (receiving) item { Working("ফাইল নেওয়া হচ্ছে…", null, null) }
    inbox.problems.forEach { item { MessageLine(Message(it, isError = true)) } }
    inbox.items.forEachIndexed { i, shared -> item(shared.id) { SharedCard(shared, i, onPayslip, onRemove) } }
    if (!receiving) item {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (checking) Small("একটি কাজ চলছে। শেষ হলে যোগ করতে পারবেন।", Ink.red)
            if (inbox.items.isNotEmpty()) Act(Icons.Check, "যাচাইয়ে যোগ করুন", onAdd, Modifier.fillMaxWidth(), Look.MAIN, !checking)
            Act(Icons.Trash, "বাদ দিন", onDiscard, Modifier.fillMaxWidth())
        }
    }
}

@Composable
private fun SharedCard(item: SharedItem, index: Int, onPayslip: (String, Boolean) -> Unit, onRemove: (String) -> Unit) = Card {
    val file = item.file
    when {
        item.text != null -> {
            Title("লেখা: দালালের কথা হিসেবে যোগ হবে")
            Body(item.text)
            Act(Icons.Trash, "সরান", { onRemove(item.id) })
        }
        file == null -> Unit
        file.kind == FileKind.AUDIO -> {
            Row(verticalAlignment = Alignment.CenterVertically) { Icon(Icons.Mic, null, Modifier.size(24.dp), Ink.green); Column(Modifier.padding(start = 10.dp)) { Title("ভয়েস নোট") } }
            Small("যোগ করার পরে “শুনে লিখুন” চাপলে লেখা হবে।")
            Act(Icons.Trash, "সরান", { onRemove(item.id) })
        }
        else -> {
            Thumbnail(file, "${file.label} ${bn(index + 1)}", true) { onRemove(item.id) }
            Small("এটি কী?", Ink.text)
            Choice("ভিসা, চুক্তিপত্র বা ডিমান্ড লেটার", !item.asPayslip) { onPayslip(item.id, false) }
            Choice("বেতনের স্লিপ বা SMS", item.asPayslip) { onPayslip(item.id, true) }
        }
    }
}

@Composable
private fun Choice(text: String, selected: Boolean, onClick: () -> Unit) =
    Row(Modifier.fillMaxWidth().selectable(selected, role = Role.RadioButton, onClick = onClick).heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
        RadioButton(selected, null)
        Column(Modifier.padding(start = 10.dp)) { Body(text) }
    }
