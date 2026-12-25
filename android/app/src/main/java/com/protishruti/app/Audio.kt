package com.protishruti.app

import android.content.Context
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.protishruti.app.data.DISCLAIMER
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.io.File
import java.util.Locale

/** Records one .m4a voice note. */
class VoiceRecorder(private val context: Context) {
    private var recorder: MediaRecorder? = null

    fun start(to: File): Boolean {
        stop()
        @Suppress("DEPRECATION")
        val r = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(context) else MediaRecorder()
        return try {
            r.setAudioSource(MediaRecorder.AudioSource.MIC)
            r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            r.setAudioSamplingRate(44_100)
            r.setAudioEncodingBitRate(64_000) // 90 seconds is about 700 KB
            r.setOutputFile(to.path)
            r.prepare()
            r.start()
            recorder = r
            true
        } catch (e: Exception) { // the microphone is in use, or missing
            r.release()
            to.delete()
            false
        }
    }

    /** False when nothing usable was recorded (stopped at once). */
    fun stop(): Boolean {
        val r = recorder ?: return false
        recorder = null
        return try { r.stop(); true } catch (e: RuntimeException) { false } finally { r.release() }
    }
}

/** Plays the voice note back before it is sent. */
class VoicePlayer {
    private var player: MediaPlayer? = null
    private val _playing = MutableStateFlow(false)
    val playing: StateFlow<Boolean> = _playing

    fun toggle(path: String) {
        if (player != null) { stop(); return }
        val p = MediaPlayer()
        player = p
        try {
            p.setDataSource(path)
            p.setOnCompletionListener { stop() }
            p.setOnErrorListener { _, _, _ -> stop(); true }
            p.prepare()
            p.start()
            _playing.value = true
        } catch (e: Exception) {
            stop()
        }
    }

    fun stop() {
        player?.release()
        player = null
        _playing.value = false
    }
}

/** Reads Bangla aloud. [available] stays false when the phone has no Bangla voice, and the button is hidden. */
class Speech(context: Context) {
    private val _available = MutableStateFlow(false)
    private val _speaking = MutableStateFlow(false)
    val available: StateFlow<Boolean> = _available
    val speaking: StateFlow<Boolean> = _speaking

    private val tts: TextToSpeech = TextToSpeech(context.applicationContext) { status ->
        if (status == TextToSpeech.SUCCESS) pickVoice()
    }

    private fun pickVoice() {
        val locale = listOf("bn-BD", "bn-IN").map(Locale::forLanguageTag).firstOrNull {
            runCatching { tts.isLanguageAvailable(it) >= TextToSpeech.LANG_AVAILABLE }.getOrDefault(false)
        } ?: return
        if (tts.setLanguage(locale) < TextToSpeech.LANG_AVAILABLE) return
        if (tts.voice?.features?.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) == true) return
        tts.setSpeechRate(0.95f)
        tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) { _speaking.value = true }
            override fun onDone(id: String?) { if (id == LAST) _speaking.value = false }
            @Deprecated("Deprecated in Java") override fun onError(id: String?) { _speaking.value = false }
            override fun onStop(id: String?, interrupted: Boolean) { _speaking.value = false }
        })
        _available.value = true
    }

    fun toggle(text: String) {
        if (_speaking.value) { stop(); return }
        val parts = spoken(text)
        parts.forEachIndexed { i, part ->
            tts.speak(part, if (i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, Bundle(),
                if (i == parts.lastIndex) LAST else "part$i")
        }
    }

    fun stop() {
        tts.stop()
        _speaking.value = false
    }

    fun close() = tts.shutdown()

    companion object {
        private const val LAST = "last"

        /** Without [1] marks and bullets, in pieces the engine accepts. */
        fun spoken(text: String): List<String> = text.replace(Regex("""\[\d+]"""), "").replace("($DISCLAIMER)", "")
            .replace("•", "").split("\n").map { it.trim() }.filter { it.isNotEmpty() }.flatMap { it.chunked(1000) }
    }
}
