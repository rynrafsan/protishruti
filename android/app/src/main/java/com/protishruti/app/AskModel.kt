package com.protishruti.app

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.protishruti.app.data.Answer
import com.protishruti.app.data.Api
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.ApiJson
import com.protishruti.app.data.MAX_QUESTION
import com.protishruti.app.data.words
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import java.io.File

enum class Asking { RECORDING, LISTENING, SEARCHING }

class AskModel(app: Application, private val saved: SavedStateHandle) : AndroidViewModel(app) {
    private val api = (app as App).api
    private val files = (app as App).files
    private val recorder = VoiceRecorder(app)

    val question: StateFlow<String> = saved.getStateFlow("question", "")
    private val _busy = MutableStateFlow<Asking?>(null)
    private val _message = MutableStateFlow<Message?>(null)
    private val _answer = MutableStateFlow(saved.get<String>("answer")?.let { runCatching { Api.parse(Answer.serializer(), it) }.getOrNull() })
    val busy: StateFlow<Asking?> = _busy
    val message: StateFlow<Message?> = _message
    val answer: StateFlow<Answer?> = _answer
    private var work: Job? = null
    private var recording: File? = null

    fun setQuestion(text: String) { saved["question"] = text.take(MAX_QUESTION) }

    fun ask(text: String = question.value) {
        if (_busy.value != null) return
        val q = text.trim()
        setQuestion(q)
        if (q.isEmpty()) { _message.value = Message("একটি প্রশ্ন লিখুন বা বলুন।", true); return }
        _answer.value = null
        saved["answer"] = null
        _message.value = null
        launch(Asking.SEARCHING) {
            val a = api.ask(q.take(MAX_QUESTION))
            _answer.value = a
            saved["answer"] = ApiJson.encodeToString(Answer.serializer(), a)
        }
    }

    fun startRecording() {
        if (_busy.value != null) return
        val file = files.newRecording()
        if (!recorder.start(file)) { _message.value = Message("মাইক্রোফোন চালু করা যায়নি। লিখে প্রশ্ন করুন।", true); return }
        recording = file
        _message.value = Message("বলুন… সর্বোচ্চ ৩০ সেকেন্ড। শেষ হলে “থামান” চাপুন।")
        launch(Asking.RECORDING) { delay(30_000); stopRecording() }
    }

    /** Write down what was said; the worker corrects it and then asks. */
    fun stopRecording() {
        val file = recording ?: return
        recording = null
        val ok = recorder.stop()
        val previous = work
        _message.value = null
        launch(Asking.LISTENING) {
            try {
                if (!ok) { _message.value = Message("রেকর্ড হয়নি। আবার চেষ্টা করুন।", true); return@launch }
                val text = api.transcribe(files.recording(file).upload("question"), (getApplication<Application>() as App).store.consent.first())
                if (text.isBlank()) { _message.value = Message("কোনো কথা শোনা যায়নি। আবার বলুন, বা লিখে দিন।", true); return@launch }
                setQuestion(text)
                _message.value = Message("লেখা হয়েছে। দেখে নিন, ভুল থাকলে ঠিক করুন, তারপর “জিজ্ঞেস করুন” চাপুন।")
            } finally {
                file.delete()
            }
        }
        previous?.cancel()
    }

    /** The worker left the screen: nothing they said is sent. */
    fun discardRecording() {
        val file = recording ?: return
        recording = null
        recorder.stop()
        file.delete()
        work?.cancel()
        _busy.value = null
        _message.value = null
    }

    fun microphoneRefused() { _message.value = Message("মাইক্রোফোনের অনুমতি নেই। ফোনের সেটিংস থেকে অনুমতি দিন, বা লিখে প্রশ্ন করুন।", true) }

    fun cancel() { if (_busy.value != Asking.RECORDING) work?.cancel() }

    private fun launch(kind: Asking, block: suspend () -> Unit) {
        _busy.value = kind
        val job = viewModelScope.launch(start = kotlinx.coroutines.CoroutineStart.LAZY) {
            try {
                block()
            } catch (e: ApiException) {
                _message.value = Message(e.problem.words(), true)
            } finally {
                if (work === coroutineContext[Job]) _busy.value = null // a newer step may already be running
            }
        }
        work = job
        job.start()
    }

    override fun onCleared() { recorder.stop(); recording?.delete() }
}
