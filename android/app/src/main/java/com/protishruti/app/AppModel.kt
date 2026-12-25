package com.protishruti.app

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.ApiJson
import com.protishruti.app.data.Attachment
import com.protishruti.app.data.BUNDLED_CONSENT
import com.protishruti.app.data.Consent
import com.protishruti.app.data.FileKind
import com.protishruti.app.data.ImportException
import com.protishruti.app.data.ImportProblem
import com.protishruti.app.data.Problem
import com.protishruti.app.data.PublicConfig
import com.protishruti.app.data.words
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable

enum class Screen { HOME, CHECK, ASK, RIGHTS, HELP, RESULT, RECORD, FEES, CHANNELS, HISTORY, SAFETY, SHARED, COMPLAINT, DRAFT, EVERYONE;
    val isTab get() = ordinal <= HELP.ordinal
}

enum class ServerState { CONNECTING, WAKING, READY, UNREACHABLE }

/** What a complaint draft starts from. */
@Serializable
data class DraftSource(val recordId: String = "", val country: String = "", val amounts: List<Double> = emptyList())

/** Something shared from another app, waiting for the worker's decision. */
@Serializable
data class SharedItem(val text: String? = null, val file: Attachment? = null, val asPayslip: Boolean = false) {
    val id get() = file?.id ?: "text"
}

@Serializable
data class Inbox(val items: List<SharedItem> = emptyList(), val problems: List<String> = emptyList())

/** Screens, server state, cached reference data, history, and what other apps shared. */
class AppModel(app: Application, private val saved: SavedStateHandle) : AndroidViewModel(app) {
    private val api = (app as App).api
    private val store = (app as App).store
    private val files = (app as App).files

    // ---- screens ----
    private val stack = saved.getStateFlow("stack", arrayListOf(Screen.HOME.name))
    val screens: StateFlow<List<String>> = stack
    val recordId: StateFlow<String?> = saved.getStateFlow("record", null)

    fun open(screen: Screen) {
        val now = stack.value
        if (now.last() == screen.name) return
        saved["stack"] = if (screen.isTab) ArrayList(listOf(Screen.HOME.name, screen.name).distinct())
        else ArrayList(now.filter { it != screen.name } + screen.name)
    }

    /** Opens a screen on top of the current one, so that back returns to it (a question asked from a result). */
    fun push(screen: Screen) {
        if (stack.value.last() != screen.name) saved["stack"] = ArrayList(stack.value.filter { it != screen.name } + screen.name)
    }

    // ---- complaint draft ----
    /** The check whose mismatches go into the draft: record, country and amounts. Null: no check was made. */
    val draftFrom: StateFlow<DraftSource> = saved.getStateFlow("draftFrom", "").map { json ->
        if (json.isEmpty()) DraftSource() else ApiJson.decodeFromString(DraftSource.serializer(), json)
    }.stateIn(viewModelScope, SharingStarted.Eagerly, DraftSource())
    /** What was filled in, as sent; empty for the sample complaint. */
    val draft: StateFlow<ArrayList<String>> = saved.getStateFlow("draft", arrayListOf<String>())

    fun openComplaint(from: DraftSource = DraftSource()) {
        saved["draftFrom"] = ApiJson.encodeToString(DraftSource.serializer(), from)
        open(Screen.COMPLAINT)
    }

    fun openDraft(fields: List<Pair<String, String>>) {
        saved["draft"] = ArrayList(fields.flatMap { listOf(it.first, it.second) })
        open(Screen.DRAFT)
    }

    suspend fun draftHtml(fields: List<String>) =
        if (fields.isEmpty()) api.sampleComplaintHtml() else api.complaintHtml(fields.chunked(2).map { it[0] to it[1] })

    suspend fun deadline(received: String, ended: String) = api.deadline(received, ended)

    fun openRecord(id: String) { saved["record"] = id; open(Screen.RECORD) }
    fun back() { if (stack.value.size > 1) saved["stack"] = ArrayList(stack.value.dropLast(1)) }

    // ---- server ----
    private val _server = MutableStateFlow(ServerState.CONNECTING)
    private val _config = MutableStateFlow<PublicConfig?>(null)
    val server: StateFlow<ServerState> = _server
    val config: StateFlow<PublicConfig?> = _config
    private var connecting: Job? = null

    fun connect() {
        if (connecting?.isActive == true) return
        connecting = viewModelScope.launch {
            val first = _config.value == null // later calls only refresh, without the waiting card
            if (first) _server.value = ServerState.CONNECTING
            val slow = launch { delay(1500); if (first) _server.value = ServerState.WAKING }
            try {
                api.health()
                slow.cancel()
                _server.value = ServerState.READY
                _config.value = api.config()
                val legal = api.legalJson()
                val topics = api.topicsJson()
                runCatching { store.saveLegal(legal); store.saveTopics(topics) } // a full disk must not stop the app
                if (_config.value?.features?.publicQa == true) {
                    val questions = api.questionsJson()
                    runCatching { store.saveQuestions(questions) }
                }
            } catch (e: ApiException) {
                slow.cancel()
                _server.value = if (_config.value == null) ServerState.UNREACHABLE else ServerState.READY
            }
        }
    }

    // ---- kept on the phone ----
    val noticeSeen = store.noticeSeen.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val legal = store.legal.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val topics = store.topics.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val questions = store.questions.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val history = store.history.stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    val consent = store.consent.stateIn(viewModelScope, SharingStarted.Eagerly, null)

    /** The text to agree to, or null when this server does not ask. Before the server answers, the app's own copy. */
    fun consentNeeded(): Consent? = when (val c = _config.value) {
        null -> BUNDLED_CONSENT
        else -> c.consent?.takeIf { it.required }
    }?.takeIf { it.version != consent.value }

    fun setConsent(version: String?, then: () -> Unit = {}) { viewModelScope.launch { store.setConsent(version); then() } }

    /** Destroys the record on the server and takes it off the list. False: try again. */
    suspend fun eraseRecord(id: String): Boolean {
        try { api.deleteRecord(id) } catch (e: ApiException) { if (e.problem != Problem.NOT_FOUND) return false }
        store.deleteHistory(id)
        return true
    }

    fun acceptNotice() { viewModelScope.launch { store.acceptNotice() } }
    fun deleteHistory(id: String) { viewModelScope.launch { store.deleteHistory(id) } }
    fun clearHistory() { viewModelScope.launch { store.clearHistory() } }

    suspend fun previewQuestion(text: String) = api.previewQuestion(text)
    suspend fun shareQuestion(text: String) = api.shareQuestion(text)

    suspend fun recordHtml(id: String) = api.recordHtml(id)

    // ---- shared from other apps ----
    val inbox = MutableStateFlow(saved.get<String>("inbox")?.let { ApiJson.decodeFromString(Inbox.serializer(), it) } ?: Inbox())
    val receiving = MutableStateFlow(false)
    private var arriving = 0 // two shares can arrive one after the other

    /** Copy everything into the cache at once and show it for review. Nothing is sent. */
    fun receive(shared: SharedIn) {
        open(Screen.SHARED)
        arriving++
        receiving.value = true
        viewModelScope.launch {
            val items = mutableListOf<SharedItem>()
            val problems = linkedSetOf<String>()
            shared.text?.let { items += SharedItem(text = it) }
            if (shared.uris.size > MAX_FILES) problems += "একসাথে ${com.protishruti.app.data.bn(MAX_FILES)}টির বেশি ফাইল নেওয়া যায় না। বাকিগুলো পরে দিন।"
            for (uri in shared.uris.take(MAX_FILES)) {
                try {
                    val got = files.bringIn(uri)
                    items += got.attachments.map { SharedItem(file = it) }
                    if (got.pagesLeftOut) problems += PDF_PAGES
                } catch (e: ImportException) {
                    problems += e.problem.words()
                }
            }
            if (shared.isEmpty) problems += ImportProblem.WRONG_TYPE.words()
            changeInbox { old ->
                // one voice note and one text at a time: the newest replaces the one before
                val kept = old.items.filterNot { o -> items.any { n -> (n.text != null && o.text != null) || (n.isAudio && o.isAudio) } }
                Inbox((kept + items).distinctBy { it.id }, (old.problems + problems).distinct())
            }
            receiving.value = --arriving > 0
        }
    }

    private val SharedItem.isAudio get() = file?.kind == FileKind.AUDIO

    fun setPayslip(id: String, payslip: Boolean) = changeInbox { box ->
        box.copy(items = box.items.map { if (it.id == id) it.copy(asPayslip = payslip) else it })
    }

    fun removeShared(id: String) = changeInbox { box ->
        files.delete(box.items.filter { it.id == id }.mapNotNull { it.file })
        box.copy(items = box.items.filter { it.id != id })
    }

    fun discardShared() {
        files.delete(inbox.value.items.mapNotNull { it.file })
        changeInbox { Inbox() }
        back()
    }

    /** Leaving the review screen without adding means the worker did not want these. */
    fun dropShared() {
        if (arriving > 0 || inbox.value == Inbox()) return
        files.delete(inbox.value.items.mapNotNull { it.file })
        changeInbox { Inbox() }
    }

    fun takeShared(): List<SharedItem> = inbox.value.items.also { changeInbox { Inbox() } }

    private fun changeInbox(change: (Inbox) -> Inbox) {
        inbox.update(change)
        saved["inbox"] = ApiJson.encodeToString(Inbox.serializer(), inbox.value)
    }

    init { connect() }

    companion object {
        const val PDF_PAGES = "PDF-এর প্রথম ৩ পাতা নেওয়া হয়েছে। বাকি পাতা দরকার হলে ছবি তুলে দিন।"
    }
}
