package com.protishruti.app

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.protishruti.app.data.Api
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.ApiJson
import com.protishruti.app.data.Attachment
import com.protishruti.app.data.CheckResult
import com.protishruti.app.data.FileKind
import com.protishruti.app.data.HistoryEntry
import com.protishruti.app.data.ImportException
import com.protishruti.app.data.ImportProblem
import com.protishruti.app.data.Imported
import com.protishruti.app.data.bn
import com.protishruti.app.data.words
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import java.io.File

class Message(val text: String, val isError: Boolean = false)

enum class Busy { IMPORTING, RECORDING, LISTENING, CHECKING }

@Serializable
data class CheckForm(
    val transcript: String = "",
    val fromVoice: Boolean = false,
    val audio: Attachment? = null,
    val documents: List<Attachment> = emptyList(),
    val payslips: List<Attachment> = emptyList(),
) {
    val attachments get() = listOfNotNull(audio) + documents + payslips
}

class CheckModel(app: Application, private val saved: SavedStateHandle) : AndroidViewModel(app) {
    private val api = (app as App).api
    private val store = (app as App).store
    private val files = (app as App).files
    private val recorder = VoiceRecorder(app)
    val player = VoicePlayer()

    val form = MutableStateFlow(restoredForm())
    private val _busy = MutableStateFlow<Busy?>(null)
    private val _seconds = MutableStateFlow(0)
    private val _message = MutableStateFlow<Message?>(null)
    private val _result = MutableStateFlow(saved.get<String>("result")?.let { Api.parse(CheckResult.serializer(), it) })
    val busy: StateFlow<Busy?> = _busy
    val seconds: StateFlow<Int> = _seconds
    val message: StateFlow<Message?> = _message
    val result: StateFlow<CheckResult?> = _result
    private var work: Job? = null
    private var recording: File? = null

    private fun restoredForm(): CheckForm {
        val form = saved.get<String>("form")?.let { ApiJson.decodeFromString(CheckForm.serializer(), it) } ?: return CheckForm()
        fun List<Attachment>.present() = filter { it.file.exists() } // Android may have cleared the cache
        return form.copy(audio = form.audio?.takeIf { it.file.exists() }, documents = form.documents.present(), payslips = form.payslips.present())
    }

    private fun change(edit: (CheckForm) -> CheckForm) {
        form.update(edit)
        saved["form"] = ApiJson.encodeToString(CheckForm.serializer(), form.value)
    }

    private fun say(text: String, isError: Boolean = false) { _message.value = Message(text, isError) }

    // ---- the promise ----
    fun setTranscript(text: String) = change {
        it.copy(transcript = text.take(MAX_TEXT), fromVoice = it.fromVoice && text.isNotBlank())
    }

    fun useSample(text: String) = change { it.copy(transcript = text, fromVoice = false) }

    fun startRecording() {
        if (_busy.value != null) return
        player.stop()
        val file = files.newRecording()
        if (!recorder.start(file)) { say("মাইক্রোফোন চালু করা যায়নি। অন্য অ্যাপ মাইক ব্যবহার করছে কি না দেখুন, বা লিখে দিন।", true); return }
        recording = file
        _message.value = null
        run(Busy.RECORDING) {
            while (_seconds.value < MAX_SECONDS) delay(200)
            finishRecording()
        }
    }

    fun stopRecording() {
        if (_busy.value != Busy.RECORDING) return
        finishRecording()
        work?.cancel()
    }

    private fun finishRecording() {
        val file = recording ?: return
        recording = null
        if (recorder.stop()) {
            setAudio(files.recording(file))
            say("রেকর্ড হয়েছে। এবার “শুনে লিখুন” চাপুন।")
        } else {
            file.delete()
            say("রেকর্ড হয়নি। আবার চেষ্টা করুন।", true)
        }
    }

    private fun setAudio(audio: Attachment?) {
        player.stop()
        form.value.audio?.let { files.delete(listOf(it)) }
        change { it.copy(audio = audio) }
    }

    fun removeAudio() = setAudio(null)

    fun noCamera() = say("ক্যামেরা খোলা যায়নি। গ্যালারি থেকে ছবি দিন।", true)

    fun microphoneRefused() = say("মাইক্রোফোনের অনুমতি নেই। ফোনের সেটিংস থেকে অনুমতি দিন, বা লিখে দিন।", true)

    fun pickAudio(uri: Uri) = importing {
        val got = files.bringIn(uri)
        val audio = got.attachments.firstOrNull { it.kind == FileKind.AUDIO }
        if (audio == null) { files.delete(got.attachments); throw ImportException(ImportProblem.WRONG_TYPE) }
        setAudio(audio)
        say("ভয়েস নোট নেওয়া হয়েছে। এবার “শুনে লিখুন” চাপুন।")
    }

    fun transcribe() {
        val audio = form.value.audio ?: return
        if (_busy.value != null) return
        player.stop()
        run(Busy.LISTENING) {
            val text = api.transcribe(audio.upload("voice-note"), store.consent.first())
            if (text.isBlank()) { say("কোনো কথা শোনা যায়নি। আবার রেকর্ড করুন, বা লিখে দিন।", true); return@run }
            change { it.copy(transcript = text.take(MAX_TEXT), fromVoice = true) }
            say("লেখা হয়েছে। পড়ে দেখুন, ভুল শব্দ বা সংখ্যা ঠিক করুন, তারপর যাচাই চাপুন।")
        }
    }

    // ---- papers ----
    fun addFiles(uris: List<Uri>, payslip: Boolean) = importing {
        val problems = linkedSetOf<String>()
        for (uri in uris) {
            try { add(files.bringIn(uri), payslip, problems) } catch (e: ImportException) { problems += e.problem.words() }
        }
        if (problems.isNotEmpty()) say(problems.joinToString(" "), true)
    }

    fun addPhoto(photo: File, payslip: Boolean) = importing {
        val problems = linkedSetOf<String>()
        add(files.bringInPhoto(photo), payslip, problems)
        if (problems.isNotEmpty()) say(problems.joinToString(" "), true)
    }

    private fun add(got: Imported, payslip: Boolean, problems: MutableSet<String>) {
        val (audio, papers) = got.attachments.partition { it.kind == FileKind.AUDIO }
        if (audio.isNotEmpty()) { files.delete(audio); problems += ImportProblem.WRONG_TYPE.words() }
        if (got.pagesLeftOut) problems += AppModel.PDF_PAGES
        addPapers(papers, payslip, problems)
    }

    private fun addPapers(papers: List<Attachment>, payslip: Boolean, problems: MutableSet<String>) {
        val room = (MAX_FILES - form.value.documents.size - form.value.payslips.size).coerceAtLeast(0)
        if (papers.size > room) {
            files.delete(papers.drop(room))
            problems += "একবারে ${bn(MAX_FILES)}টির বেশি কাগজ দেওয়া যায় না।"
        }
        val taken = papers.take(room)
        change { if (payslip) it.copy(payslips = it.payslips + taken) else it.copy(documents = it.documents + taken) }
    }

    fun remove(item: Attachment) {
        files.delete(listOf(item))
        change { it.copy(documents = it.documents - item, payslips = it.payslips - item) }
    }

    /** Add what another app shared to the check in progress. */
    fun addShared(items: List<SharedItem>) {
        val problems = linkedSetOf<String>()
        for (item in items) {
            val file = item.file
            when {
                item.text != null -> change { f ->
                    f.copy(transcript = listOf(f.transcript.trim(), item.text).filter { it.isNotEmpty() }.joinToString("\n").take(MAX_TEXT))
                }
                file == null -> Unit
                file.kind == FileKind.AUDIO -> setAudio(file)
                else -> addPapers(listOf(file), item.asPayslip, problems)
            }
        }
        if (problems.isNotEmpty()) say(problems.joinToString(" "), true)
        else if (items.any { it.file?.kind == FileKind.AUDIO }) say("ভয়েস নোট যোগ হয়েছে। এবার “শুনে লিখুন” চাপুন।")
        else _message.value = null
    }

    // ---- the check ----
    fun check(onDone: () -> Unit) {
        val f = form.value
        if (_busy.value != null) return
        if (f.transcript.isBlank()) {
            say(if (f.audio != null) "আগে “শুনে লিখুন” চাপুন, তারপর লেখাটি দেখে নিন।" else "ভয়েস নোট দিন বা দালালের কথা লিখে দিন।", true)
            return
        }
        player.stop()
        run(Busy.CHECKING) {
            val json = api.check(f.transcript.trim(), f.fromVoice, f.audio?.upload("voice-note"),
                f.documents.mapIndexed { i, a -> a.upload("document-${i + 1}") },
                f.payslips.mapIndexed { i, a -> a.upload("payslip-${i + 1}") }, store.consent.first())
            val r = Api.parse(CheckResult.serializer(), json)
            saved["result"] = json
            _result.value = r
            files.delete(f.attachments) // the copies are not needed any more
            change { CheckForm() }
            _message.value = null
            r.recordId?.let { id ->
                runCatching {
                    store.addHistory(HistoryEntry(id, System.currentTimeMillis(), r.flags.count { it.severity == "critical" },
                        r.flags.count { it.severity == "warning" }, r.flags.count { it.severity == "info" }))
                }
            }
            onDone()
        }
    }

    fun cancel() {
        if (_busy.value != Busy.CHECKING && _busy.value != Busy.LISTENING) return
        work?.cancel()
        say("বাতিল করা হয়েছে। আপনি যা দিয়েছেন তা এখানেই আছে।")
    }

    private fun importing(block: suspend () -> Unit) {
        if (_busy.value != null) return
        _message.value = null
        run(Busy.IMPORTING) { block() }
    }

    private fun run(kind: Busy, block: suspend () -> Unit) {
        _busy.value = kind
        _seconds.value = 0
        if (kind == Busy.CHECKING || kind == Busy.LISTENING) _message.value = null
        work = viewModelScope.launch {
            val start = System.nanoTime()
            val clock = launch { while (true) { delay(250); _seconds.value = ((System.nanoTime() - start) / 1_000_000_000).toInt() } }
            try {
                block()
            } catch (e: ApiException) {
                say(e.problem.words() + if (kind == Busy.CHECKING) " আপনি যা দিয়েছেন তা এখানেই আছে।" else "", true)
            } catch (e: ImportException) {
                say(e.problem.words(), true)
            } finally {
                clock.cancel()
                _busy.value = null
            }
        }
    }

    override fun onCleared() {
        recorder.stop()
        player.stop()
    }

    private companion object { const val MAX_SECONDS = 90 }
}
