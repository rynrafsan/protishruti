package com.protishruti.app.ui

import android.content.Context
import android.content.Intent
import android.provider.CalendarContract
import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.protishruti.app.DraftSource
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.Consent
import com.protishruti.app.data.Deadline
import com.protishruti.app.data.DraftForm
import com.protishruti.app.data.Legal
import com.protishruti.app.data.Option
import com.protishruti.app.data.Problem
import com.protishruti.app.data.asOfDate
import com.protishruti.app.data.isoDate
import com.protishruti.app.data.money
import com.protishruti.app.data.utcTime
import com.protishruti.app.data.words
import kotlinx.coroutines.launch

private const val ROWS = 3
private const val UNKNOWN = "জানা নেই"
private val ORDER = listOf("প্রথম", "দ্বিতীয়", "তৃতীয়")
private val FIELDS = listOf("amount", "date", "paid_to", "method", "receipt")

/** The same form as the website. The server works out the draft and keeps nothing of it. */
@Composable
fun ComplaintScreen(
    legal: Legal?, from: DraftSource, onDraft: (List<Pair<String, String>>) -> Unit, onSample: () -> Unit,
    deadline: suspend (String, String) -> Deadline, onCheck: () -> Unit, speaking: Boolean = false, onSpeak: ((String) -> Unit)? = null,
) {
    val form = legal?.complaint
    var country by rememberSaveable(from) { mutableStateOf(from.country) }
    var worker by rememberSaveable { mutableStateOf("") }
    var held by rememberSaveable { mutableStateOf(false) }
    var abroad by rememberSaveable { mutableStateOf(false) }
    // three rows of five answers, flat, so that Android can keep them when the phone needs the memory
    var cells by rememberSaveable(from) {
        mutableStateOf(ArrayList(List(ROWS * FIELDS.size) { i -> if (i % FIELDS.size == 0) from.amounts.getOrNull(i / FIELDS.size)?.let(::money).orEmpty() else "" }))
    }
    var rows by rememberSaveable(from) { mutableIntStateOf(from.amounts.size.coerceIn(1, ROWS)) }
    fun set(i: Int, value: String) { cells = ArrayList(cells).also { it[i] = value } }

    Page {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Heading("অভিযোগের খসড়া বানান")
                Body("যাচাইয়ের রেকর্ড আর কয়টি প্রশ্নের উত্তর থেকে একটি বাংলা অভিযোগ তৈরি হবে। প্রিন্ট করে বা PDF করে নিজে জমা দেবেন। যা জানা নেই, খালি রাখুন।", Ink.muted)
            }
        }
        item { Card { Act(Icons.File, "নমুনা অভিযোগ দেখুন", onSample, Modifier.fillMaxWidth(), Look.GOLD); Small("বানানো ঘটনা, দেখার জন্য") } }
        if (form == null) {
            item { Card { Body("ফর্মটি আনতে একবার ইন্টারনেট লাগবে।") } }
            return@Page
        }
        item {
            Card(border = Ink.green) {
                if (from.recordId.isNotEmpty()) {
                    Small("আপনার যাচাইয়ের রেকর্ড থেকে অমিলগুলো খসড়ায় আসবে।")
                    Small(from.recordId)
                } else {
                    Small("এখনো কোনো যাচাইয়ের রেকর্ড নেই। আগে যাচাই করলে অমিলগুলো খসড়ায় আসবে।")
                    Act(Icons.Check, "যাচাই করুন", onCheck)
                }
                Picker("কোন দেশ", legal?.caps?.namesBn.orEmpty().map { Option(it.key, it.value) }, country) { country = it }
                Picker("কর্মী", form.workers, worker) { worker = it }
            }
        }
        repeat(rows) { r ->
            val at = r * FIELDS.size
            item {
                Card {
                    Title("${ORDER[r]} টাকা দেওয়া")
                    OutlinedTextField(cells[at], { set(at, it.take(15)) }, Modifier.fillMaxWidth(), singleLine = true, textStyle = MaterialTheme.typography.bodyLarge,
                        label = { Text("কত টাকা") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                    DayPicker("কবে", cells[at + 1]) { set(at + 1, it) }
                    Picker("কাকে", form.paidTo, cells[at + 2]) { set(at + 2, it) }
                    Picker("কীভাবে", form.methods, cells[at + 3]) { set(at + 3, it) }
                    Picker("রসিদ", form.receipt, cells[at + 4]) { set(at + 4, it) }
                }
            }
            PayWarning(form, cells[at + 3], cells[at + 4])
        }
        if (rows < ROWS) item { Act(Icons.Money, "আরেকবার টাকা দিয়েছি", { rows++ }) }
        item {
            Card {
                Tick("পাসপোর্ট বা কাগজপত্র আটকে রেখেছে", held) { held = it }
                Tick("কর্মী এখন বিদেশে আছেন", abroad) { abroad = it }
                Act(Icons.Write, "খসড়া তৈরি করুন", {
                    onDraft(buildList {
                        add("record_id" to from.recordId); add("country" to country); add("worker" to worker)
                        if (held) add("papers_held" to "true")
                        if (abroad) add("abroad" to "true")
                        cells.take(rows * FIELDS.size).forEachIndexed { i, v -> add(FIELDS[i % FIELDS.size] to v) }
                    })
                }, Modifier.fillMaxWidth(), Look.MAIN)
                Small("নাম, ফোন আর পরিচয় নম্বর এখানে চাই না। প্রিন্ট করার পর হাতে লিখবেন। এই ফর্মের কিছুই আমরা রাখি না।")
            }
        }
        item { DeadlineCard(deadline, speaking, onSpeak) }
        item { Card(border = Ink.gold) { Body(form.filing); Small(form.disclaimer); HelpNumbers() } }
    }
}

@Composable
private fun DeadlineCard(load: suspend (String, String) -> Deadline, speaking: Boolean, onSpeak: ((String) -> Unit)?) {
    var received by rememberSaveable { mutableStateOf("") }
    var ended by rememberSaveable { mutableStateOf("") }
    var found by remember { mutableStateOf<Deadline?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    Card {
        Heading("অভিযোগের পর কত দিন?", small = true)
        Body("অভিযোগ জমা হওয়ার তারিখ দিন। আইনের ৪১ ধারার শেষ দিনগুলো দেখুন।")
        DayPicker("অভিযোগ জমা হওয়ার তারিখ", received) { received = it; found = null }
        DayPicker("তদন্ত শেষ হওয়ার তারিখ (জানা থাকলে)", ended) { ended = it; found = null }
        Act(Icons.History, "শেষ দিন দেখুন", {
            problem = null
            scope.launch {
                try { found = load(received, ended) } catch (e: ApiException) {
                    problem = if (e.problem == Problem.BAD_INPUT) "তারিখটি ঠিক করে দিন।" else e.problem.words()
                }
            }
        }, Modifier.fillMaxWidth(), Look.MAIN, received.isNotEmpty())
        problem?.let { Body(it, Ink.red) }
        found?.let { DeadlineDays(it, speaking, onSpeak) { title, day -> context.addToCalendar(title, day) } }
    }
}

@Composable
fun DeadlineDays(d: Deadline, speaking: Boolean = false, onSpeak: ((String) -> Unit)? = null, onCalendar: (String, String) -> Unit) =
    Column(Modifier.semantics { liveRegion = LiveRegionMode.Polite }, Arrangement.spacedBy(10.dp)) {
        listOf(Triple("investigation", d.investigationLabel, d.investigationBy to d.investigationByBn),
            Triple("settlement", d.settleLabel, d.settleBy to d.settleByBn)).forEach { (key, label, day) ->
            Small(label)
            Heading(day.second + if (d.approximate) " (আনুমানিক)" else "", small = true, color = if (key in d.passed) Ink.red else Ink.green)
            Act(Icons.History, "ক্যালেন্ডারে রাখুন", { onCalendar(label, day.first) })
        }
        Listen(speaking, onSpeak) {
            val about = if (d.approximate) " (আনুমানিক)" else ""
            "${d.investigationLabel}: ${d.investigationByBn}$about।\n${d.settleLabel}: ${d.settleByBn}$about।\n${d.noteBn}\n${d.actionBn}"
        }
        Small(d.noteBn)
        d.law?.let { WebLink(it.label, it.url) }
        Title(d.actionBn)
        HelpNumbers()
    }

/** The worker's own calendar app opens with the day filled in; they press save. */
private fun Context.addToCalendar(title: String, iso: String) {
    val day = utcTime(iso) ?: return
    val event = Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI).putExtra(CalendarContract.Events.TITLE, title)
        .putExtra(CalendarContract.EXTRA_EVENT_ALL_DAY, true).putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, day)
        .putExtra(CalendarContract.EXTRA_EVENT_END_TIME, day).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    runCatching { startActivity(event) }.onFailure { Toast.makeText(this, "ক্যালেন্ডার অ্যাপ নেই। তারিখটি লিখে রাখুন।", Toast.LENGTH_LONG).show() }
}

// ---- shared parts ---------------------------------------------------------------------------------------

/** Cash, a personal account or no receipt: the server's own warning, here and in the fee calculator. */
fun LazyListScope.PayWarning(form: DraftForm, method: String, receipt: String) {
    val hits = listOfNotNull(form.warnings[method], if (receipt == "no") form.warnings["no_receipt"] else null)
    if (hits.isNotEmpty()) item {
        Card(border = Ink.red) {
            Row { Icon(Icons.Warning, null, Modifier.size(24.dp), Ink.red); Column(Modifier.padding(start = 10.dp)) { Title(hits.joinToString(" "), Ink.red) } }
            Small(form.paymentRule, Ink.text)
            form.paymentRuleUrl?.let { WebLink("সরকারি নোটিশ", it) }
        }
    }
}

/** One answer from a short list. [blank] is the "not known" choice; null leaves it out. */
@Composable
fun Picker(label: String, options: List<Option>, value: String, blank: String? = UNKNOWN, onPick: (String) -> Unit) {
    var open by rememberSaveable { mutableStateOf(false) }
    val all = listOfNotNull(blank?.let { Option("", it) }) + options
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Small(label, Ink.text)
        Act(Icons.Down, all.firstOrNull { it.value == value }?.label ?: UNKNOWN, { open = true }, Modifier.fillMaxWidth())
    }
    if (open) AlertDialog(
        onDismissRequest = { open = false },
        title = { Text(label) },
        text = {
            LazyColumn {
                items(all, key = { it.value }) { o ->
                    Row(Modifier.fillMaxWidth().selectable(o.value == value, role = Role.RadioButton) { onPick(o.value); open = false }
                        .heightIn(min = 52.dp).padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(o.value == value, null)
                        Column(Modifier.padding(start = 12.dp)) { Body(o.label) }
                    }
                }
            }
        },
        confirmButton = { Act(Icons.Close, "বন্ধ করুন", { open = false }) },
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DayPicker(label: String, iso: String, onPick: (String) -> Unit) {
    var open by rememberSaveable { mutableStateOf(false) }
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Small(label, Ink.text)
        Act(Icons.History, if (iso.isEmpty()) "তারিখ দিন" else asOfDate(iso)!!, { open = true }, Modifier.fillMaxWidth())
    }
    if (open) {
        val state = rememberDatePickerState(utcTime(iso))
        DatePickerDialog({ open = false }, confirmButton = { Act(Icons.Check, "ঠিক আছে", { state.selectedDateMillis?.let { onPick(isoDate(it)) }; open = false }, look = Look.MAIN) },
            dismissButton = { Act(Icons.Trash, "খালি রাখুন", { onPick(""); open = false }) }) { DatePicker(state) }
    }
}

@Composable
private fun Tick(text: String, on: Boolean, change: (Boolean) -> Unit) =
    Row(Modifier.fillMaxWidth().toggleable(on, role = Role.Checkbox, onValueChange = change).heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(on, null)
        Column(Modifier.padding(start = 12.dp)) { Body(text) }
    }

/** Asked before the first voice note or paper leaves the phone. */
@Composable
fun ConsentDialog(consent: Consent, onAgree: () -> Unit, onClose: () -> Unit) = AlertDialog(
    onDismissRequest = onClose,
    title = { Text("আপনার সম্মতি দরকার") },
    text = { Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(10.dp)) { Body(consent.textBn); Title("আমার বয়স ১৮ বা তার বেশি, আর আমি রাজি।") } },
    confirmButton = { Act(Icons.Check, "আমি রাজি", onAgree, look = Look.MAIN) },
    dismissButton = { Act(Icons.Close, "রাজি নই", onClose) },
)

/** The worker's own "delete my data": asks once, then says what happened. */
@Composable
fun EraseRecord(id: String, erase: suspend (String) -> Boolean) {
    var asking by rememberSaveable(id) { mutableStateOf(false) }
    var done by rememberSaveable(id) { mutableStateOf<Boolean?>(null) }
    val scope = rememberCoroutineScope()
    if (done == true) { Title("রেকর্ড মুছে দেওয়া হয়েছে", Ink.green); return }
    Act(Icons.Trash, "রেকর্ড মুছুন", { asking = true }, Modifier.fillMaxWidth())
    if (done == false) Body("মোছা যায়নি। আবার চেষ্টা করুন।", Ink.red)
    if (asking) AlertDialog(
        onDismissRequest = { asking = false },
        title = { Text("রেকর্ড মুছবেন?") },
        text = { Body("রেকর্ডটি মুছলে আর ফেরত আনা যাবে না। মুছবেন?") },
        confirmButton = { Act(Icons.Trash, "মুছুন", { asking = false; scope.launch { done = erase(id) } }, look = Look.MAIN) },
        dismissButton = { Act(Icons.Close, "থাক", { asking = false }) },
    )
}
