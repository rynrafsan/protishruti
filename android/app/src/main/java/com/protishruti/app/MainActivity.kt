package com.protishruti.app

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.protishruti.app.ui.AskScreen
import com.protishruti.app.ui.ChannelsScreen
import com.protishruti.app.ui.CheckActions
import com.protishruti.app.ui.CheckScreen
import com.protishruti.app.ui.EveryoneScreen
import com.protishruti.app.ui.FeesScreen
import com.protishruti.app.ui.Frame
import com.protishruti.app.ui.ComplaintScreen
import com.protishruti.app.ui.ConsentDialog
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.protishruti.app.ui.HelpScreen
import com.protishruti.app.ui.HistoryScreen
import com.protishruti.app.ui.HomeScreen
import com.protishruti.app.ui.NoticeScreen
import com.protishruti.app.ui.ProtishrutiTheme
import com.protishruti.app.ui.RecordScreen
import com.protishruti.app.ui.ResultScreen
import com.protishruti.app.ui.RightsScreen
import com.protishruti.app.ui.SafetyScreen
import com.protishruti.app.ui.SharedScreen

class MainActivity : ComponentActivity() {
    private val app: AppModel by viewModels()
    private val check: CheckModel by viewModels()
    private val ask: AskModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) { // not after a rotation: the same share must not arrive twice
            (application as App).files.sweep()
            sharedIn(intent, packageName)?.let(app::receive)
        }
        setContent { ProtishrutiTheme { Root(app, check, ask) } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        sharedIn(intent, packageName)?.let(app::receive)
    }

    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations) { // Android silences the microphone in the background anyway
            check.stopRecording()
            check.player.stop()
            ask.discardRecording()
        }
    }

    fun keepAwake(on: Boolean) {
        if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }
}

@Composable
private fun MainActivity.Root(app: AppModel, check: CheckModel, ask: AskModel) {
    val content = (application as App).content
    val seen by app.noticeSeen.collectAsStateWithLifecycle()
    if (seen == null) return // read from disk in a moment
    if (seen == false) { NoticeScreen(content, app::acceptNotice); return }

    val screens by app.screens.collectAsStateWithLifecycle()
    val server by app.server.collectAsStateWithLifecycle()
    val config by app.config.collectAsStateWithLifecycle()
    val legal by app.legal.collectAsStateWithLifecycle()
    val names = legal?.caps?.namesBn.orEmpty()
    val screen = Screen.valueOf(screens.last())

    val speech = remember { Speech(this) }
    val canSpeak by speech.available.collectAsStateWithLifecycle()
    val speaking by speech.speaking.collectAsStateWithLifecycle()
    val onSpeak: ((String) -> Unit)? = if (canSpeak && config?.features?.readAloud != false) speech::toggle else null
    DisposableEffect(Unit) { onDispose { speech.close() } }
    LifecycleEventEffect(Lifecycle.Event.ON_START) { app.connect() }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { speech.stop() }
    LaunchedEffect(screen) {
        speech.stop()
        if (screen != Screen.CHECK) { check.stopRecording(); check.player.stop() }
        if (screen != Screen.ASK) ask.discardRecording()
        if (screen != Screen.SHARED) app.dropShared()
    }
    val result by check.result.collectAsStateWithLifecycle()
    val lastResult: (() -> Unit)? = if (result != null) ({ app.open(Screen.RESULT) }) else null
    BackHandler(screens.size > 1) { app.back() }

    val busy by check.busy.collectAsStateWithLifecycle()
    LaunchedEffect(busy) { keepAwake(busy == Busy.CHECKING || busy == Busy.RECORDING) }

    // nothing recorded or photographed leaves the phone before the worker has agreed
    var waiting by remember { mutableStateOf<(() -> Unit)?>(null) }
    val agreed by app.consent.collectAsStateWithLifecycle()
    fun afterConsent(action: () -> Unit) { if (app.consentNeeded() == null) action() else waiting = action }
    waiting?.let { action ->
        val text = app.consentNeeded()
        if (text == null) LaunchedEffect(Unit) { waiting = null }
        else ConsentDialog(text, onAgree = { waiting = null; app.setConsent(text.version, action) }, onClose = { waiting = null })
    }
    val complaint: (() -> Unit)? = if (legal?.complaint != null) ({ app.openComplaint(result.draftSource()) }) else null

    val everyone: (() -> Unit)? = if (config?.features?.publicQa == true) ({ app.open(Screen.EVERYONE) }) else null

    Frame(screen, screens.size > 1, app::back, app::open) {
        when (screen) {
            Screen.HOME -> HomeScreen(content, server, app::connect, app::open, lastResult, complaint, everyone)
            Screen.CHECK -> {
                val form by check.form.collectAsStateWithLifecycle()
                val seconds by check.seconds.collectAsStateWithLifecycle()
                val message by check.message.collectAsStateWithLifecycle()
                val playing by check.player.playing.collectAsStateWithLifecycle()
                val actions = remember {
                    CheckActions(check::setTranscript, check::useSample, check::startRecording, check::stopRecording, check::microphoneRefused, check::pickAudio,
                        { check.form.value.audio?.let { check.player.toggle(it.path) } }, check::removeAudio, { afterConsent(check::transcribe) }, check::addFiles, check::addPhoto,
                        check::remove, { afterConsent { check.check { app.open(Screen.RESULT) } } }, check::cancel, check::noCamera)
                }
                CheckScreen(content, form, busy, seconds, message, playing, config, actions, lastResult)
            }
            Screen.RESULT -> {
                result?.let { r ->
                    ResultScreen(r, content, names, BuildConfig.BASE_URL, speaking, onSpeak,
                        onAsk = { app.push(Screen.ASK); ask.ask(it) }, onHelp = { app.push(Screen.HELP) }, onRecord = app::openRecord,
                        onAgain = { app.open(Screen.CHECK) }, recordDays = config?.recordDays, onErase = config?.recordDays?.let { app::eraseRecord }, onComplaint = complaint)
                } ?: LaunchedEffect(Unit) { app.open(Screen.CHECK) }
            }
            Screen.RECORD -> {
                val id by app.recordId.collectAsStateWithLifecycle()
                id?.let { RecordScreen(it, BuildConfig.BASE_URL, load = app::recordHtml) }
            }
            Screen.ASK -> {
                val question by ask.question.collectAsStateWithLifecycle()
                val asking by ask.busy.collectAsStateWithLifecycle()
                val message by ask.message.collectAsStateWithLifecycle()
                val answer by ask.answer.collectAsStateWithLifecycle()
                val topics by app.topics.collectAsStateWithLifecycle()
                AskScreen(content, question, asking, message, answer, topics?.topics.orEmpty(), config?.asrEnabled != false, names, speaking, onSpeak,
                    ask::setQuestion, ask::ask, { afterConsent(ask::startRecording) }, ask::stopRecording, ask::microphoneRefused, ask::cancel, app::connect,
                    everyone, app::previewQuestion, if (everyone != null) app::shareQuestion else null)
            }
            Screen.RIGHTS -> RightsScreen(content, legal, { app.open(Screen.FEES) }, { app.open(Screen.HELP) })
            Screen.FEES -> FeesScreen(content, legal, speaking, onSpeak, app::connect)
            Screen.HELP -> HelpScreen(content, complaint)
            Screen.CHANNELS -> ChannelsScreen(content, config)
            Screen.SAFETY -> SafetyScreen(content, config, server, BuildConfig.BASE_URL, BuildConfig.VERSION_NAME,
                if (agreed != null) ({ app.setConsent(null) }) else null)
            Screen.HISTORY -> {
                val history by app.history.collectAsStateWithLifecycle()
                HistoryScreen(history, app::openRecord, app::deleteHistory, app::clearHistory, { app.open(Screen.CHECK) },
                    onErase = config?.recordDays?.let { app::eraseRecord },
                    onDraft = if (legal?.complaint != null) ({ id -> app.openComplaint(DraftSource(id)) }) else null)
            }
            Screen.COMPLAINT -> {
                val from by app.draftFrom.collectAsStateWithLifecycle()
                ComplaintScreen(legal, from, app::openDraft, { app.openDraft(emptyList()) }, app::deadline, { app.open(Screen.CHECK) }, speaking, onSpeak)
            }
            Screen.DRAFT -> {
                val fields by app.draft.collectAsStateWithLifecycle()
                RecordScreen("complaint", BuildConfig.BASE_URL, "খসড়া তৈরি হচ্ছে…") { app.draftHtml(fields) }
            }
            Screen.EVERYONE -> {
                val questions by app.questions.collectAsStateWithLifecycle()
                EveryoneScreen(content, questions, speaking, onSpeak, { app.open(Screen.ASK) }, app::connect)
            }
            Screen.SHARED -> {
                val inbox by app.inbox.collectAsStateWithLifecycle()
                val receiving by app.receiving.collectAsStateWithLifecycle()
                SharedScreen(inbox, receiving, busy != null, app::setPayslip, app::removeShared,
                    onAdd = { check.addShared(app.takeShared()); app.open(Screen.CHECK) }, onDiscard = app::discardShared)
            }
        }
    }
}

/** What the last check says about the complaint: its record, country and the amounts paid. */
private fun com.protishruti.app.data.CheckResult?.draftSource() =
    if (this?.recordId == null) DraftSource() else DraftSource(recordId, promise.country.orEmpty(), promise.feesPaid.mapNotNull { it.amountBdt })
