package com.protishruti.app.ui

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.widget.Toast
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.protishruti.app.Message
import com.protishruti.app.data.OfficialNote
import com.protishruti.app.data.money

// ---- leaving the app ---------------------------------------------------------------------------------

private fun Context.launch(intent: Intent, otherwise: String) {
    try {
        startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (e: ActivityNotFoundException) {
        Toast.makeText(this, otherwise, Toast.LENGTH_LONG).show()
    }
}

/** Opens the dialler with the number filled in. The worker presses call. */
fun Context.dial(number: String) = launch(Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", number, null)), "ফোন করার অ্যাপ নেই। নম্বর: $number")

fun Context.browse(url: String) {
    val uri = Uri.parse(url)
    if (uri.scheme == "https" || uri.scheme == "http") launch(Intent(Intent.ACTION_VIEW, uri), "ব্রাউজার খোলা যায়নি।")
}

/** Links that come from the server: phone numbers go to the dialler, web pages to the browser. */
fun Context.follow(href: String) = if (href.startsWith("tel:")) dial(href.removePrefix("tel:")) else browse(href)

fun Context.shareText(text: String) =
    launch(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), "পাঠান"), "পাঠানো যায়নি।")

fun Context.copy(label: String, text: String) {
    getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(label, text))
    if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, "কপি হয়েছে", Toast.LENGTH_SHORT).show() // newer phones say so themselves
}

// ---- layout ---------------------------------------------------------------------------------------------

/** A scrolling page. On tablets the text column keeps a readable width. */
@Composable
fun Page(state: LazyListState = rememberLazyListState(), content: LazyListScope.() -> Unit) {
    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(Modifier.widthIn(max = 640.dp).fillMaxWidth(), state, PaddingValues(16.dp, 16.dp, 16.dp, 32.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp), content = content)
    }
}

/** A number in a circle that grows with the font size. */
@Composable
fun Number(text: String) {
    val size = with(LocalDensity.current) { 34.dp * fontScale.coerceIn(1f, 1.6f) }
    Box(Modifier.size(size).clip(CircleShape).background(Ink.green), Alignment.Center) {
        Text(text, color = Color.White, style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
fun Card(color: Color = Ink.sheet, border: Color = Ink.line, content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(12.dp), color, border = BorderStroke(1.dp, border)) {
        Column(Modifier.padding(16.dp), Arrangement.spacedBy(10.dp), content = content)
    }
}

@Composable
fun Heading(text: String, small: Boolean = false, color: Color = Ink.green) =
    Text(text, Modifier.semantics { heading() }, color,
        style = if (small) MaterialTheme.typography.titleLarge else MaterialTheme.typography.headlineMedium)

@Composable
fun Title(text: String, color: Color = Ink.text) = Text(text, color = color, style = MaterialTheme.typography.titleMedium)

@Composable
fun Body(text: String, color: Color = Ink.text) = Text(text, color = color, style = MaterialTheme.typography.bodyMedium)

@Composable
fun Small(text: String, color: Color = Ink.muted) = Text(text, color = color, style = MaterialTheme.typography.bodySmall)

@Composable
fun Line(modifier: Modifier = Modifier) = Box(modifier.fillMaxWidth().height(1.dp).background(Ink.line))

// ---- buttons -----------------------------------------------------------------------------------------------

enum class Look { MAIN, GOLD, PLAIN }

/** Every action has a picture and a word. Text wraps instead of being cut at large font sizes. */
@Composable
fun Act(icon: ImageVector, text: String, onClick: () -> Unit, modifier: Modifier = Modifier, look: Look = Look.PLAIN, enabled: Boolean = true) {
    val shape = RoundedCornerShape(10.dp)
    val sized = modifier.heightIn(min = if (look == Look.PLAIN) 48.dp else 56.dp)
    val padding = PaddingValues(horizontal = 14.dp, vertical = 10.dp)
    val inside: @Composable RowScope.() -> Unit = {
        Icon(icon, null, Modifier.size(22.dp))
        Spacer(Modifier.width(10.dp))
        Text(text, Modifier.weight(1f, fill = false), style = MaterialTheme.typography.labelLarge)
    }
    when (look) {
        Look.PLAIN -> OutlinedButton(onClick, sized, enabled, shape, ButtonDefaults.outlinedButtonColors(Color.White, Ink.green),
            border = BorderStroke(1.dp, if (enabled) Ink.green else Ink.line), contentPadding = padding, content = inside)
        Look.MAIN -> Button(onClick, sized, enabled, shape, ButtonDefaults.buttonColors(Ink.green, Color.White), contentPadding = padding, content = inside)
        Look.GOLD -> Button(onClick, sized, enabled, shape, ButtonDefaults.buttonColors(Ink.gold, Ink.darkGreen), contentPadding = padding, content = inside)
    }
}

@Composable
fun CallButton(number: String, label: String, note: String?, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    Act(Icons.Phone, if (note.isNullOrBlank()) label else "$label · $note", { context.dial(number) }, modifier.fillMaxWidth(), Look.GOLD)
}

/** The two numbers that go under every warning. */
@Composable
fun HelpNumbers() {
    CallButton("16135", "১৬১৩৫", "প্রবাসবন্ধু (টোল ফ্রি)")
    CallButton("16699", "১৬৬৯৯", "বিনা খরচে আইনি সহায়তা")
}

/** A tappable row for a list: icon, text, arrow. */
@Composable
fun LinkRow(icon: ImageVector, title: String, text: String? = null, onClick: () -> Unit) {
    Surface(onClick, Modifier.fillMaxWidth().heightIn(min = 56.dp), shape = RoundedCornerShape(12.dp), color = Ink.sheet, border = BorderStroke(1.dp, Ink.line)) {
        Row(Modifier.padding(16.dp, 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, Modifier.size(26.dp), Ink.green)
            Column(Modifier.weight(1f).padding(horizontal = 14.dp)) { Title(title); text?.let { Small(it) } }
            Icon(Icons.Next, null, Modifier.size(20.dp), Ink.muted)
        }
    }
}

@Composable
fun WebLink(title: String, url: String) {
    val context = LocalContext.current
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable(role = Role.Button) { context.browse(url) }.heightIn(min = 48.dp).padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Link, null, Modifier.size(20.dp), Ink.green)
        Text(title, Modifier.padding(start = 10.dp), Ink.green, style = MaterialTheme.typography.titleSmall)
    }
}

@Composable
fun QuestionChip(text: String, onClick: () -> Unit) {
    Surface(onClick, Modifier.fillMaxWidth().heightIn(min = 48.dp), shape = RoundedCornerShape(10.dp), color = Color.White, border = BorderStroke(1.dp, Ink.line)) {
        Row(Modifier.padding(14.dp, 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Ask, null, Modifier.size(20.dp), Ink.green)
            Text(text, Modifier.padding(start = 10.dp), Ink.green, style = MaterialTheme.typography.titleSmall)
        }
    }
}

/** A section the reader opens when they want it. */
@Composable
fun Foldable(title: String, content: @Composable ColumnScope.() -> Unit) {
    var open by rememberSaveable(title) { mutableStateOf(false) }
    Column {
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable(role = Role.Button) { open = !open }
            .semantics { stateDescription = if (open) "খোলা" else "বন্ধ" }.heightIn(min = 48.dp).padding(vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f), Ink.green, style = MaterialTheme.typography.titleSmall)
            Icon(Icons.Down, null, Modifier.size(20.dp).rotate(if (open) 180f else 0f), Ink.green)
        }
        AnimatedVisibility(open) { Column(verticalArrangement = Arrangement.spacedBy(8.dp), content = content) }
    }
}

// ---- notices ------------------------------------------------------------------------------------------------

/** Read out by TalkBack as soon as it changes. */
@Composable
fun MessageLine(message: Message?) {
    if (message == null) return
    val color = if (message.isError) Ink.red else Ink.green
    Row(Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite }, verticalAlignment = Alignment.CenterVertically) {
        Icon(if (message.isError) Icons.Warning else Icons.Info, if (message.isError) "সমস্যা" else null, Modifier.size(22.dp), color)
        Text(message.text, Modifier.padding(start = 10.dp), color, style = MaterialTheme.typography.titleSmall)
    }
}

@Composable
fun PrototypeNotice(text: String) {
    Surface(Modifier.fillMaxWidth(), RoundedCornerShape(12.dp), Color(0xFFFBF5E4), border = BorderStroke(1.dp, Ink.gold)) {
        Row(Modifier.padding(14.dp)) {
            Icon(Icons.Info, null, Modifier.size(22.dp), Ink.text)
            Column(Modifier.padding(start = 10.dp)) { Title("প্রোটোটাইপ"); Small(text, Ink.text) }
        }
    }
}

@Composable
fun Working(title: String, text: String?, onCancel: (() -> Unit)?) {
    Card(border = Ink.green) {
        Text(title, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleMedium)
        LinearProgressIndicator(Modifier.fillMaxWidth(), Ink.green, Ink.line)
        text?.let { Small(it) }
        onCancel?.let { Act(Icons.Close, "বাতিল করুন", it) }
    }
}

/** Date of the last official check; red while a change waits for a person, or when the check is old. */
@Composable
fun OfficialLine(note: OfficialNote?) {
    if (note == null) return
    listOfNotNull(note.changeBn.takeIf { note.changed }, note.staleBn.takeIf { note.stale }).forEach { MessageLine(Message(it, true)) }
    note.checkedBn?.let { Small("সরকারি পাতা সর্বশেষ যাচাই: $it") }
}

/** Hidden when the phone has no Bangla voice ([onSpeak] is null). */
@Composable
fun Listen(speaking: Boolean, onSpeak: ((String) -> Unit)?, text: () -> String) {
    if (onSpeak != null) Act(if (speaking) Icons.Stop else Icons.Speaker, if (speaking) "থামান" else "শুনুন", { onSpeak(text()) }, Modifier.fillMaxWidth())
}

// ---- amounts -------------------------------------------------------------------------------------------------

/** One labelled bar. The number is always written out, so the bar itself is not read aloud. */
@Composable
fun AmountBar(label: String, amount: Double, max: Double, color: Color) {
    Column(Modifier.fillMaxWidth()) {
        Row { Box(Modifier.weight(1f).padding(end = 10.dp)) { Small(label, Ink.text) }; Text("${money(amount)} টাকা", fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodySmall) }
        Box(Modifier.fillMaxWidth().padding(top = 2.dp).height(12.dp).clip(RoundedCornerShape(3.dp)).background(Ink.paper).clearAndSetSemantics { }) {
            val share = if (max > 0) (amount / max).coerceIn(0.0, 1.0).toFloat() else 0f
            if (share > 0) Box(Modifier.fillMaxWidth(share).height(12.dp).background(color))
        }
    }
}
