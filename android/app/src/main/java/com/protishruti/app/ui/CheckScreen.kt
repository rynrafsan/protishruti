package com.protishruti.app.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.protishruti.app.App
import com.protishruti.app.Busy
import com.protishruti.app.CheckForm
import com.protishruti.app.MAX_FILES
import com.protishruti.app.Message
import com.protishruti.app.data.Attachment
import com.protishruti.app.data.Content
import com.protishruti.app.data.FileKind
import com.protishruti.app.data.PublicConfig
import com.protishruti.app.data.bn
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/** What the screen can ask for; the model does the work. Defaults let tests draw the screen alone. */
class CheckActions(
    val type: (String) -> Unit = {},
    val sample: (String) -> Unit = {},
    val record: () -> Unit = {},
    val stopRecording: () -> Unit = {},
    val refused: () -> Unit = {},
    val pickAudio: (android.net.Uri) -> Unit = {},
    val play: () -> Unit = {},
    val removeAudio: () -> Unit = {},
    val transcribe: () -> Unit = {},
    val addFiles: (List<android.net.Uri>, Boolean) -> Unit = { _, _ -> },
    val addPhoto: (File, Boolean) -> Unit = { _, _ -> },
    val remove: (Attachment) -> Unit = {},
    val check: () -> Unit = {},
    val cancel: () -> Unit = {},
    val noCamera: () -> Unit = {},
)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CheckScreen(
    content: Content, form: CheckForm, busy: Busy?, seconds: Int, message: Message?, playing: Boolean, config: PublicConfig?, act: CheckActions,
    onLastResult: (() -> Unit)? = null,
) {
    val voiceOn = config?.asrEnabled != false // unknown until the server answers
    val free = busy == null
    val pickAudio = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { it?.let(act.pickAudio) }
    val record = rememberMicrophone(act.record, act.refused)

    Page {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Heading("প্রতিশ্রুতি যাচাই করুন")
                Body("দালালের কথা দিন, কাগজের ছবি দিন, তারপর যাচাই চাপুন।", Ink.muted)
            }
        }
        item { PrototypeNotice(content.notice) }
        onLastResult?.let { item { LinkRow(Icons.File, "শেষ ফলাফল দেখুন", "এইমাত্র করা যাচাইয়ের ফলাফল", it) } }
        item {
            Card {
                StepTitle("১", "দালাল কী বলেছে?")
                if (voiceOn) {
                    if (busy == Busy.RECORDING) {
                        Act(Icons.Stop, "থামান · ${bn(seconds)} সেকেন্ড", act.stopRecording, Modifier.fillMaxWidth(), Look.GOLD)
                        Small("সর্বোচ্চ ৯০ সেকেন্ড। নিজের ভাষায় বলুন।")
                    } else {
                        Act(Icons.Mic, "রেকর্ড করুন", record, Modifier.fillMaxWidth(), if (form.audio == null) Look.MAIN else Look.PLAIN, free)
                        Act(Icons.File, "ভয়েস নোট ফাইল দিন", { pickAudio.launch("audio/*") }, Modifier.fillMaxWidth(), enabled = free)
                    }
                } else {
                    Small("এই সার্ভারে ভয়েস চালু নেই, তাই কথাগুলো লিখে দিন।", Ink.text)
                }
                run { // a voice note stays visible and removable even when the server cannot listen
                    if (form.audio != null && busy != Busy.RECORDING) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Act(if (playing) Icons.Stop else Icons.Play, if (playing) "থামান" else "শুনে দেখুন", act.play, Modifier.weight(1f, fill = false))
                            IconButton(act.removeAudio, Modifier.size(48.dp), enabled = free) { Icon(Icons.Trash, "ভয়েস নোট সরান", tint = Ink.red) }
                        }
                        if (busy == Busy.LISTENING) Working("শুনে লেখা হচ্ছে… ${bn(seconds)} সেকেন্ড", null, act.cancel)
                        else if (voiceOn) Act(Icons.Write, "শুনে লিখুন", act.transcribe, Modifier.fillMaxWidth(), Look.MAIN, free)
                    }
                }
                OutlinedTextField(form.transcript, act.type, Modifier.fillMaxWidth(), enabled = free || busy == Busy.RECORDING, minLines = 4,
                    textStyle = MaterialTheme.typography.bodyLarge, label = { Text("দালালের কথা") },
                    placeholder = { Text("যেমন: ${content.samples.first().text}", color = Ink.muted) })
                if (form.audio != null) Small("লেখা থাকলে সেটাই ব্যবহার হবে।")
                if (form.fromVoice) Small("ভয়েস থেকে লেখা। ভুল শব্দ বা সংখ্যা ঠিক করে নিন।", Ink.red)
                Small("নমুনা দিয়ে দেখুন:")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    content.samples.forEach { s -> Act(Icons.Chat, s.label, { act.sample(s.text) }, enabled = free) }
                }
            }
        }
        item {
            Card {
                StepTitle("২", "কাগজপত্র")
                Small("ভিসা, চুক্তিপত্র বা ডিমান্ড লেটারের ছবি। PDF হলে প্রথম ৩ পাতা নেওয়া হয়। পরীক্ষার জন্য নমুনা .json ফাইলও চলবে।")
                if (config?.readsPhotos == false) Small("অফলাইন মোড: শুধু .json নমুনা কাগজ পড়া যায়", Ink.red)
                Papers(form.documents, false, free, act)
            }
        }
        item {
            Card {
                StepTitle("৩", "বেতনের স্লিপ")
                Small("ঐচ্ছিক, বিদেশে পৌঁছানোর পরে। পে-স্লিপ বা বেতনের SMS-এর স্ক্রিনশট দিলে কম বেতন, বড় কাটা আর দেরি ধরা যায়।")
                Papers(form.payslips, true, free, act)
            }
        }
        item {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                MessageLine(message)
                if (busy == Busy.IMPORTING) Working("ফাইল নেওয়া হচ্ছে…", null, null)
                if (busy == Busy.CHECKING) {
                    Working("মিলিয়ে দেখা হচ্ছে… ${bn(seconds)} সেকেন্ড",
                        "AI প্রতিটি কাগজ পড়ছে, প্রতিটিতে এক মিনিট পর্যন্ত লাগতে পারে। নিয়মগুলো তারপর সিদ্ধান্ত নেয়।", act.cancel)
                } else {
                    Act(Icons.Check, "যাচাই করুন", act.check, Modifier.fillMaxWidth(), Look.MAIN, free)
                    Small("এই বোতাম চাপার আগে কাগজ ফোনের বাইরে যায় না।")
                }
            }
        }
        item { Card { Title(content.rulesDecide.title); Small(content.rulesDecide.text) } }
    }
}

/** Asks for the microphone the first time it is needed, then runs [onGranted]. */
@Composable
fun rememberMicrophone(onGranted: () -> Unit, onRefused: () -> Unit): () -> Unit {
    val context = LocalContext.current
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { if (it) onGranted() else onRefused() }
    return {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) onGranted()
        else ask.launch(Manifest.permission.RECORD_AUDIO)
    }
}

@Composable
private fun StepTitle(number: String, text: String) = Row(verticalAlignment = Alignment.CenterVertically) {
    Number(number)
    Box(Modifier.padding(start = 10.dp)) { Heading(text, small = true) }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Papers(items: List<Attachment>, payslip: Boolean, enabled: Boolean, act: CheckActions) {
    val context = LocalContext.current
    var photo by rememberSaveable { mutableStateOf<String?>(null) } // the camera app can push this app out of memory
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { taken ->
        photo?.let { File(it) }?.let { if (taken) act.addPhoto(it, payslip) else it.delete() }
        photo = null
    }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(MAX_FILES)) { if (it.isNotEmpty()) act.addFiles(it, payslip) }
    val document = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { if (it.isNotEmpty()) act.addFiles(it, payslip) }

    if (items.isNotEmpty()) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items.forEachIndexed { i, item -> Thumbnail(item, "${item.label} ${bn(i + 1)}", enabled) { act.remove(item) } }
        }
    }
    Act(Icons.Camera, "ছবি তুলুন", {
        val file = (context.applicationContext as App).files.newPhoto()
        photo = file.path
        runCatching { camera.launch(FileProvider.getUriForFile(context, "${context.packageName}.files", file)) }.onFailure { photo = null; file.delete(); act.noCamera() }
    }, Modifier.fillMaxWidth(), enabled = enabled)
    Act(Icons.Photo, "গ্যালারি থেকে দিন", { gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
        Modifier.fillMaxWidth(), enabled = enabled)
    Act(Icons.File, "PDF বা ফাইল দিন", { document.launch(arrayOf("application/pdf", "image/*", "application/json", "application/octet-stream")) },
        Modifier.fillMaxWidth(), enabled = enabled)
}

@Composable
fun Thumbnail(item: Attachment, name: String, enabled: Boolean, onRemove: () -> Unit) {
    val picture by produceState<ImageBitmap?>(null, item.path) {
        if (item.kind == FileKind.IMAGE) value = withContext(Dispatchers.IO) {
            BitmapFactory.decodeFile(item.path, BitmapFactory.Options().apply { inSampleSize = 4 })?.asImageBitmap()
        }
    }
    val shape = RoundedCornerShape(8.dp)
    Box(Modifier.size(104.dp).clip(shape).background(Color.White).border(1.dp, Ink.line, shape)) {
        val shown = picture
        if (shown != null) Image(shown, name, Modifier.size(104.dp), contentScale = ContentScale.Crop)
        else Column(Modifier.align(Alignment.Center), horizontalAlignment = Alignment.CenterHorizontally) { Icon(Icons.File, null, tint = Ink.green); Small(item.label) }
        IconButton(onRemove, Modifier.align(Alignment.TopEnd).size(48.dp), enabled) {
            Icon(Icons.Close, "$name সরান", Modifier.clip(CircleShape).background(Ink.red).padding(5.dp).size(16.dp), Color.White)
        }
    }
}
