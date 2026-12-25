package com.protishruti.app.data

import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import okhttp3.Call
import okhttp3.Callback
import okhttp3.FormBody
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.io.InterruptedIOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** What went wrong, in terms a worker can act on. The server's own message is never shown. */
enum class Problem { OFFLINE, TIMEOUT, VOICE_OFF, VOICE_FAILED, TOO_LARGE, NO_FACTS, UPSET, BAD_INPUT, NOT_FOUND, SERVER }

class ApiException(val problem: Problem, cause: Throwable? = null) : IOException(problem.name, cause)

/** FastAPI sends `detail` as a string, or as a list of field errors. */
fun errorDetail(body: String): String? = runCatching {
    when (val detail = (ApiJson.parseToJsonElement(body) as? JsonObject)?.get("detail")) {
        is JsonPrimitive -> detail.contentOrNull
        is JsonArray -> detail.joinToString("; ") { ((it as? JsonObject)?.get("msg") as? JsonPrimitive)?.contentOrNull.orEmpty() }
        else -> null
    }
}.getOrNull()

/** A short machine word beside `detail`, for answers the app has its own text for. */
private fun errorCode(body: String): String? = runCatching {
    ((ApiJson.parseToJsonElement(body) as? JsonObject)?.get("code") as? JsonPrimitive)?.contentOrNull
}.getOrNull()

fun problemFor(status: Int, body: String): Problem {
    val detail = errorDetail(body).orEmpty()
    val code = errorCode(body)
    return when {
        code == "no_facts" -> Problem.NO_FACTS
        code == "no_facts_upset" -> Problem.UPSET
        "ASR is disabled" in detail -> Problem.VOICE_OFF
        status == 413 || "larger than 25 MB" in detail -> Problem.TOO_LARGE
        "Speech-to-text" in detail || "ASR_BACKEND" in detail -> Problem.VOICE_FAILED
        status == 404 -> Problem.NOT_FOUND
        status in 400..499 && status != 429 -> Problem.BAD_INPUT
        else -> Problem.SERVER
    }
}

/** A file ready to send. The server reads the type from the name, so the extension must be right. */
class Upload(val file: File, val name: String, val mime: String)

class Api(private val baseUrl: String, timeoutSeconds: Long = 240) {
    private val http = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .readTimeout(timeoutSeconds, TimeUnit.SECONDS) // the free server sleeps, and each paper can take a minute
        .callTimeout(timeoutSeconds, TimeUnit.SECONDS)
        .build()

    suspend fun health() { send(get("/health")) }
    suspend fun config(): PublicConfig = parse(PublicConfig.serializer(), send(get("/api/public-config")))
    suspend fun legalJson(): String = send(get("/api/legal"))
    suspend fun topicsJson(): String = send(get("/api/ask/topics"))
    suspend fun recordHtml(id: String): String = send(get("/api/records/$id"))

    /** The worker's own "delete my data". */
    suspend fun deleteRecord(id: String) { send(Request.Builder().url("$baseUrl/api/records/$id").delete().build()) }

    /** A page to print. The server works it out and keeps nothing. */
    suspend fun complaintHtml(fields: List<Pair<String, String>>): String =
        send(post("/api/complaint", FormBody.Builder().apply { fields.forEach { (k, v) -> add(k, v) } }.build()))
    suspend fun sampleComplaintHtml(): String = send(get("/complaint/demo"))
    suspend fun deadline(received: String, ended: String): Deadline =
        parse(Deadline.serializer(), send(get("/api/deadline?received=$received&ended=$ended")))

    suspend fun questionsJson(): String = send(get("/api/questions"))
    /** The question with numbers and contacts taken out. The server saves nothing yet. */
    suspend fun previewQuestion(question: String): String = question("/api/questions/preview", question).question
    /** Hands in a question without a name. Returns the server's words for the worker. */
    suspend fun shareQuestion(question: String): String = question("/api/questions", question).messageBn
    private suspend fun question(path: String, text: String) =
        parse(SharedQuestion.serializer(), send(post(path, FormBody.Builder().add("question", text).build())))

    suspend fun transcribe(audio: Upload, consent: String? = null): String {
        val body = form().addFormDataPart("audio", audio.name, audio.body())
        consent?.let { body.addFormDataPart("consent", it) }
        return parse(Transcript.serializer(), send(post("/api/transcribe", body.build()))).text
    }

    suspend fun ask(question: String): Answer =
        parse(Answer.serializer(), send(post("/api/ask", FormBody.Builder().add("question", question).build())))

    /** Returns the raw reply so that it can be kept across a restart; read it with [parse]. */
    suspend fun check(transcript: String, fromVoice: Boolean, audio: Upload?, documents: List<Upload>, payslips: List<Upload>,
                      consent: String? = null): String {
        val body = form().addFormDataPart("transcript", transcript)
        if (fromVoice) body.addFormDataPart("from_voice", "true")
        consent?.let { body.addFormDataPart("consent", it) }
        audio?.let { body.addFormDataPart("audio", it.name, it.body()) }
        documents.forEach { body.addFormDataPart("documents", it.name, it.body()) }
        payslips.forEach { body.addFormDataPart("payslips", it.name, it.body()) }
        return send(post("/api/check", body.build()))
    }

    private fun get(path: String) = Request.Builder().url(baseUrl + path).build()
    private fun post(path: String, body: RequestBody) = Request.Builder().url(baseUrl + path).post(body).build()
    private fun form() = MultipartBody.Builder().setType(MultipartBody.FORM)
    private fun Upload.body() = file.asRequestBody(mime.toMediaType())

    private suspend fun send(request: Request): String = suspendCancellableCoroutine { waiting ->
        val call = http.newCall(request)
        waiting.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (waiting.isActive) waiting.resumeWithException(readable(e))
            }

            override fun onResponse(call: Call, response: Response) {
                val result = runCatching {
                    response.use {
                        val text = it.body.string()
                        if (!it.isSuccessful) throw ApiException(problemFor(it.code, text))
                        text
                    }
                }
                if (!waiting.isActive) return
                result.fold({ waiting.resume(it) }, { waiting.resumeWithException(readable(it)) })
            }
        })
    }

    private fun readable(e: Throwable): Throwable = when (e) {
        is ApiException -> e
        is InterruptedIOException -> ApiException(Problem.TIMEOUT, e)
        else -> ApiException(Problem.OFFLINE, e)
    }

    companion object {
        /** A reply that is not the expected JSON is a server problem, not a crash. */
        fun <T> parse(type: KSerializer<T>, json: String): T =
            try { ApiJson.decodeFromString(type, json) } catch (e: IllegalArgumentException) { throw ApiException(Problem.SERVER, e) }
    }
}
