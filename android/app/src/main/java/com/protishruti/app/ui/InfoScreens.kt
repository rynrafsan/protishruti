package com.protishruti.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.protishruti.app.ServerState
import com.protishruti.app.data.Content
import com.protishruti.app.data.HistoryEntry
import com.protishruti.app.data.Legal
import com.protishruti.app.data.PublicConfig
import com.protishruti.app.data.amountFrom
import com.protishruti.app.data.asOfDate
import com.protishruti.app.data.bn
import com.protishruti.app.data.capFor
import com.protishruti.app.data.date
import com.protishruti.app.data.money
import com.protishruti.app.data.severityWord

@Composable
fun RightsScreen(content: Content, legal: Legal?, onFees: () -> Unit, onHelp: () -> Unit) = Page {
    item { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.rights.title); Body(content.rights.text, Ink.muted) } }
    content.rights.laws.forEach { law ->
        item {
            Card {
                Text("${law.unit} ${law.number}", color = Ink.green, style = MaterialTheme.typography.headlineSmall)
                Heading(law.title, small = true, color = Ink.text)
                Body(law.text)
                Row { Icon(Icons.Check, null, Modifier.size(20.dp), Ink.muted); Column(Modifier.padding(start = 8.dp)) { Small(law.uses) } }
                val official = if (law.unit == "ধারা") legal?.laws?.get(law.number) else null
                (official?.url ?: legal?.act?.url)?.let { WebLink("সরকারি আইনের পাতা", it) }
                official?.checkedBn?.let { Small("সর্বশেষ যাচাই: $it") }
                if (official?.changed == true) Title("এই ধারায় পরিবর্তন এসেছে, যাচাই চলছে।", Ink.red)
            }
        }
    }
    item { LinkRow(Icons.Money, "খরচের হিসাব", content.fees.title, onFees) }
    item { LinkRow(Icons.Help, "বের হওয়ার পথ", content.help.title, onHelp) }
    legal?.checkLinks?.takeIf { it.isNotEmpty() }?.let { links ->
        item {
            Card {
                Heading(content.checkLinks.title, small = true)
                Body(content.checkLinks.text)
                links.forEach { l -> Column { Title(l.countryBn); WebLink(l.titleBn, l.url); Small("${l.noteBn} আমরা খুলে দেখেছি: ${l.openedBn}") } }
            }
        }
    }
    item {
        Card(border = Ink.gold) {
            Body(content.legalReview)
            Foldable("সূত্রগুলো দেখুন") {
                if (legal == null) Small("সার্ভারের সাথে একবার যুক্ত হলে সূত্রগুলো এখানে আসবে।")
                legal?.sources?.forEach { WebLink(it.title, it.url) }
            }
        }
    }
}

private val QUICK = listOf(1, 2, 3, 4, 6)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun FeesScreen(content: Content, legal: Legal?, speaking: Boolean = false, onSpeak: ((String) -> Unit)? = null, onRetry: () -> Unit) {
    var country by rememberSaveable { mutableStateOf<String?>(null) }
    var amount by rememberSaveable { mutableStateOf("") }
    var choosing by rememberSaveable { mutableStateOf(false) }
    var worker by rememberSaveable { mutableStateOf("male") }
    var method by rememberSaveable { mutableStateOf("") }
    var receipt by rememberSaveable { mutableStateOf("") }
    val form = legal?.complaint
    val caps = legal?.caps?.takeIf { it.capsBdt.isNotEmpty() }
    Page {
        item { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.fees.title); Body(content.fees.text, Ink.muted) } }
        if (caps == null) {
            item {
                Card {
                    Body("সরকারি খরচের তালিকা আনতে একবার ইন্টারনেট লাগবে। এরপর ইন্টারনেট ছাড়াও চলবে।")
                    Act(Icons.Refresh, "আবার চেষ্টা করুন", onRetry)
                }
            }
            return@Page
        }
        val code = country?.takeIf { it in caps.capsBdt } ?: caps.capsBdt.keys.first()
        val listed = caps.capsBdt.getValue(code)
        val cap = capFor(listed, code, worker)
        val paid = amountFrom(amount)
        item {
            Card {
                Small("কোন দেশে যাচ্ছেন?", Ink.text)
                Act(Icons.Down, "${caps.namesBn[code] ?: code}: সীমা ${money(listed)} টাকা", { choosing = true }, Modifier.fillMaxWidth())
                form?.let { Picker("কে যাচ্ছেন?", it.workers, worker, blank = null) { v -> worker = v } }
                OutlinedTextField(amount, { amount = it.take(15) }, Modifier.fillMaxWidth(), singleLine = true, textStyle = MaterialTheme.typography.bodyLarge,
                    label = { Text("মোট কত টাকা চাওয়া হয়েছে বা দিয়েছেন?") }, placeholder = { Text("যেমন ৪০০০০০", color = Ink.muted) },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    QUICK.forEach { n -> Act(Icons.Money, "${bn(n)} লাখ", { amount = bn(n * 100_000) }) }
                }
                form?.let {
                    Picker("টাকা কীভাবে দিয়েছেন বা দেবেন?", it.methods, method) { v -> method = v }
                    Picker("রসিদ আছে?", it.receipt, receipt) { v -> receipt = v }
                }
            }
        }
        if (form != null) PayWarning(form, method, receipt)
        if (cap == null) item {
            Card(border = Ink.violet) {
                Heading("সরকারি সীমা পাওয়া যায়নি", small = true, color = Ink.text)
                Body("নারী কর্মীর এই কাজের জন্য কোনো সরকারি খরচের সীমা আমরা পাইনি, তাই হিসাব করা হয়নি। ১৬১৩৫ নম্বরে ফোন করে জেনে নিন।")
                CallButton("16135", "১৬১৩৫", "প্রবাসবন্ধু (টোল ফ্রি)")
            }
        } else item {
            val over = paid > cap
            Card(Ink.sheet, if (over) Ink.red else Ink.line) {
                Column(Modifier.semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite }, Arrangement.spacedBy(8.dp)) {
                    if (over) Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Critical, null, Modifier.size(26.dp), Ink.red)
                        Text("সীমার চেয়ে ${money(paid - cap)} টাকা বেশি" + if (cap > 0) " (${bn(java.lang.String.format(java.util.Locale.US, "%.1f", paid / cap))} গুণ)" else "",
                            Modifier.padding(start = 10.dp), Ink.red, style = MaterialTheme.typography.titleLarge)
                    } else Heading(if (paid > 0) "সরকারি সীমার মধ্যে আছে" else "টাকার পরিমাণ দিন", small = true, color = Ink.text)
                }
                AmountBar("সরকারি সীমা", cap, maxOf(cap, paid), Ink.gold)
                if (paid > 0) AmountBar("আপনার টাকা", paid, maxOf(cap, paid), if (over) Ink.red else Ink.green)
                Body(if (over) "বেশি টাকা নেওয়ার অভিযোগ বিএমইটি-তে করা যায়। রসিদ চান, প্রমাণ রাখুন, প্রবাসবন্ধু ১৬১৩৫-এ ফোন করুন।"
                    else "সীমার মধ্যে থাকলেও প্রতিটি টাকার রসিদ নিন।")
                caps.special[code]?.let { Title(it, Ink.violet) }
                Listen(speaking, onSpeak) {
                    listOfNotNull("সরকারি সীমা ${money(cap)} টাকা।", if (over) "আপনার টাকা সীমার চেয়ে ${money(paid - cap)} টাকা বেশি। বেশি টাকা নেওয়ার অভিযোগ বিএমইটি-তে করা যায়। রসিদ চান, প্রমাণ রাখুন, প্রবাসবন্ধু ১৬১৩৫-এ ফোন করুন।"
                        else "সীমার মধ্যে থাকলেও প্রতিটি টাকার রসিদ নিন।", form?.warnings?.get(method), if (receipt == "no") form?.warnings?.get("no_receipt") else null, caps.special[code]).joinToString("\n")
                }
                if (over) CallButton("16135", "১৬১৩৫", "প্রবাসবন্ধু (টোল ফ্রি)")
            }
        }
        item {
            Card {
                Small(listOfNotNull(asOfDate(caps.asOf)?.let { "তালিকার তারিখ: $it।" }, "আইনি দল চূড়ান্ত যাচাই করবে।").joinToString(" "))
                caps.officialUrl?.let {
                    WebLink("বিএমইটির নোটিশ, ${caps.sourceDateBn.orEmpty()}", it)
                    OfficialLine(legal?.official?.fees?.takeIf { n -> n.changed || n.stale })
                    Small("সর্বশেষ যাচাই: ${legal?.official?.fees?.checkedBn ?: caps.verifiedBn.orEmpty()}। সীমাটি পুরুষ কর্মীর জন্য। আইনজীবীর যাচাই বাকি।")
                }
                caps.sources["_list"]?.takeIf { it != caps.officialUrl }?.let { WebLink("সরকারি খরচের তালিকা", it) }
                caps.sources["MY"]?.takeIf { it != caps.officialUrl }?.let { WebLink("মালয়েশিয়া: সংশোধিত সীমা", it) }
            }
        }
        item { PrototypeNotice(content.notice) }
    }
    if (choosing && caps != null) AlertDialog(
        onDismissRequest = { choosing = false },
        title = { Text("কোন দেশে যাচ্ছেন?") },
        text = {
            LazyColumn {
                items(caps.capsBdt.entries.toList(), key = { it.key }) { (code, cap) ->
                    Row(Modifier.fillMaxWidth().selectable(code == (country ?: caps.capsBdt.keys.first()), role = Role.RadioButton) { country = code; choosing = false }
                        .heightIn(min = 56.dp).padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(code == (country ?: caps.capsBdt.keys.first()), null)
                        Column(Modifier.padding(start = 12.dp)) { Title(caps.namesBn[code] ?: code); Small("সীমা ${money(cap)} টাকা") }
                    }
                }
            }
        },
        confirmButton = { Act(Icons.Close, "বন্ধ করুন", { choosing = false }) },
    )
}

@Composable
fun HelpScreen(content: Content, onComplaint: (() -> Unit)? = null) = Page {
    item { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.help.title); Body(content.help.text, Ink.muted) } }
    item {
        Card(Ink.sheet, Ink.red) {
            Row { Icon(Icons.Warning, null, Modifier.size(26.dp), Ink.red); Column(Modifier.padding(start = 10.dp)) { Body(content.help.emergency) } }
            CallButton("999", "৯৯৯", "জরুরি")
        }
    }
    content.help.lanes.forEach { lane ->
        item { Column(Modifier.padding(top = 8.dp)) { Heading(lane.title); Body(lane.text, Ink.muted) } }
        lane.steps.forEachIndexed { i, step ->
            item {
                Card {
                    Title("${bn(i + 1)}. ${step.title}")
                    Body(step.text)
                    step.call?.let { CallButton(it.number, it.label, it.note) }
                    step.tag?.let { Small(it) }
                    if (step.draft != null && onComplaint != null) Act(Icons.Write, step.draft, onComplaint, Modifier.fillMaxWidth(), Look.MAIN)
                }
            }
        }
    }
    item { Card(border = Ink.gold) { Body(content.help.reality) } }
}

/** The website sets the two words to type apart; quotation marks do that here. */
private fun String.keywords() = replace("যাচাই লিখে", "“যাচাই” লিখে").replace("লাগলে সাহায্য লিখুন", "লাগলে “সাহায্য” লিখুন")

@Composable
fun ChannelsScreen(content: Content, config: PublicConfig?) {
    val context = androidx.compose.ui.platform.LocalContext.current
    Page {
        item {
            Card {
                Heading(content.whatsapp.title)
                Body(content.whatsapp.text)
                content.whatsapp.steps.forEachIndexed { i, s -> Column { Title("${bn(i + 1)}. ${s.title.keywords()}"); Body(s.text.keywords(), Ink.muted) } }
                val link = config?.whatsappLink
                if (link != null) {
                    Act(Icons.Chat, "WhatsApp-এ চ্যাট শুরু করুন", { context.browse(link) }, Modifier.fillMaxWidth(), Look.GOLD)
                    config.whatsappNumber?.let { Small(it) }
                } else Small(content.whatsapp.pilot, Ink.violet)
            }
        }
        item {
            Card {
                Heading("imo থেকে এই অ্যাপে")
                Body("দালালের সাথে imo-তে কথা হলে বার্তা, ছবি বা ভয়েস নোট এখানে এনে যাচাই করতে পারেন।")
                listOf(
                    "imo-তে বার্তা, ছবি বা ভয়েস নোটটি চেপে ধরে রাখুন" to "“শেয়ার” থাকলে সেটি চাপুন।",
                    "তালিকা থেকে “প্রতিশ্রুতিতে যাচাই” বেছে নিন" to "এখানে দেখে নেওয়ার একটি পাতা খুলবে। আপনি বোতাম না চাপলে কিছু পাঠানো হয় না।",
                    "শেয়ার না থাকলে" to "লেখা কপি করে “যাচাই” পাতায় বসান, আর ছবির স্ক্রিনশট নিয়ে গ্যালারি থেকে দিন।",
                    "ফলাফল ফেরত পাঠান" to "ফলাফলের পাতায় “পরিবারকে পাঠান” চেপে imo বেছে নিন।",
                ).forEachIndexed { i, (title, text) -> Column { Title("${bn(i + 1)}. $title"); Body(text, Ink.muted) } }
                Small("imo-র সব সংস্করণে কী শেয়ার করা যায় তা এখনো পরীক্ষা করা হয়নি। প্রতিশ্রুতি imo-র ভেতরে চলে না।", Ink.violet)
            }
        }
    }
}

@Composable
fun SafetyScreen(content: Content, config: PublicConfig?, server: ServerState, baseUrl: String, version: String,
                 onWithdraw: (() -> Unit)? = null) = Page {
    item { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Heading(content.safety.title); Body(content.safety.text, Ink.muted) } }
    item { PrototypeNotice(content.notice) }
    content.safety.items.forEach { item { Card { Title(it.title); Body(it.text) } } }
    item {
        Card {
            Title("এই ফোনে যা থাকে")
            Body("শুধু আগের যাচাইয়ের আইডি, তারিখ আর কয়টি অমিল, এবং সরকারি খরচের তালিকা। ছবি আর ভয়েস নোটের কপি যাচাইয়ের পরে মুছে ফেলা হয়।")
            onWithdraw?.let {
                Small("আপনি কাগজ ও ভয়েস দেওয়ার জন্য রাজি হয়েছেন।")
                Act(Icons.Close, "রাজি ফিরিয়ে নিন", it, Modifier.fillMaxWidth())
            }
        }
    }
    item {
        Card {
            Heading("এই সার্ভারে যা চালু আছে", small = true)
            if (config == null) Body(if (server == ServerState.UNREACHABLE) "সার্ভারে পৌঁছানো যায়নি" else "সার্ভার চালু হচ্ছে…")
            else {
                Status(config.asrEnabled, if (config.asrEnabled) "ভয়েস থেকে লেখা চালু (${if (config.asrBackend == "groq") "Whisper" else "Bengali.AI"})" else "ভয়েস থেকে লেখা বন্ধ, লিখে দিন")
                Status(config.readsPhotos, if (config.readsPhotos) "AI দিয়ে কাগজ পড়া চালু (${config.llmProvider})" else "অফলাইন মোড: শুধু .json নমুনা কাগজ পড়া যায়")
                config.chainValid?.let { Status(it, if (it) "রেকর্ড চেইন অক্ষত" else "রেকর্ড চেইনে সমস্যা") }
            }
        }
    }
    item {
        Card {
            Heading("পরিচিতি", small = true)
            Body(content.about.disclaimer)
            Small(content.about.team)
            if (config?.features?.updateNotice == true) WebLink("সরকারি তথ্যের দৈনিক যাচাই", "$baseUrl/status")
            WebLink("Documentation for judges", "$baseUrl/docs")
            Small("সংস্করণ ${bn(version)}")
        }
    }
}

@Composable
private fun Status(on: Boolean, text: String) = Row(verticalAlignment = Alignment.CenterVertically) {
    Icon(if (on) Icons.Info else Icons.Warning, if (on) "চালু" else "বন্ধ", Modifier.size(20.dp), if (on) Ink.green else Ink.red)
    Column(Modifier.padding(start = 10.dp)) { Body(text) }
}

@Composable
fun HistoryScreen(history: List<HistoryEntry>, onOpen: (String) -> Unit, onDelete: (String) -> Unit, onClear: () -> Unit,
                  onCheck: () -> Unit, onErase: (suspend (String) -> Boolean)? = null, onDraft: ((String) -> Unit)? = null) {
    var deleting by rememberSaveable { mutableStateOf<String?>(null) }
    Page {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Heading("আগের যাচাই")
                Body("পরীক্ষামূলক সার্ভার রেকর্ড মুছে ফেলতে পারে, তাই দরকারি রেকর্ড PDF করে রাখুন। এই তালিকা শুধু আপনার ফোনে থাকে।", Ink.muted)
            }
        }
        if (history.isEmpty()) item { Card { Body("এখনো কোনো যাচাই করা হয়নি।"); Act(Icons.Check, "যাচাই করুন", onCheck, Modifier.fillMaxWidth(), Look.MAIN) } }
        history.forEach { h ->
            item(h.id) {
                Card {
                    Title(date(h.time))
                    Small("রেকর্ড ${h.id}")
                    val counts = listOf("critical" to h.critical, "warning" to h.warning, "info" to h.info).filter { it.second > 0 }
                    Body(if (counts.isEmpty()) "দেখানো কাগজে অমিল পাওয়া যায়নি। এর মানে চাকরিটি নিরাপদ, তা নয়।" else counts.joinToString(" · ") { "${bn(it.second)}টি ${severityWord(it.first)}" })
                    Act(Icons.File, "রেকর্ড খুলুন", { onOpen(h.id) }, Modifier.fillMaxWidth())
                    onDraft?.let { Act(Icons.Write, "অভিযোগের খসড়া বানান", { it(h.id) }, Modifier.fillMaxWidth()) }
                    onErase?.let { EraseRecord(h.id, it) }
                    Act(Icons.Trash, "তালিকা থেকে মুছুন", { deleting = h.id }, Modifier.fillMaxWidth())
                }
            }
        }
        if (history.size > 1) item { Act(Icons.Trash, "সব মুছুন", { deleting = ALL }, Modifier.fillMaxWidth()) }
    }
    deleting?.let { id ->
        AlertDialog(
            onDismissRequest = { deleting = null },
            title = { Text(if (id == ALL) "পুরো তালিকা মুছবেন?" else "তালিকা থেকে মুছবেন?") },
            text = { Body("রেকর্ড আইডি না থাকলে এই রেকর্ড আর খোলা যাবে না। সার্ভারের রেকর্ড এতে মোছে না।") },
            confirmButton = { Act(Icons.Trash, "মুছুন", { if (id == ALL) onClear() else onDelete(id); deleting = null }, look = Look.MAIN) },
            dismissButton = { Act(Icons.Close, "থাক", { deleting = null }) },
        )
    }
}

private const val ALL = "*"
