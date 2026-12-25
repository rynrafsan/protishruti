package com.protishruti.app.data

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNamingStrategy

/** Server replies. Only the fields the app shows; anything else is ignored, and anything may be missing. */
@OptIn(ExperimentalSerializationApi::class)
val ApiJson = Json {
    ignoreUnknownKeys = true
    coerceInputValues = true
    explicitNulls = false
    namingStrategy = JsonNamingStrategy.SnakeCase
}

@Serializable
data class PublicConfig(
    val llmProvider: String? = null,
    val asrEnabled: Boolean = false,
    val asrBackend: String? = null,
    val chainValid: Boolean? = null,
    val whatsappNumber: String? = null,
    val whatsappLink: String? = null,
    val consent: Consent? = null,
    val recordDays: Double? = null,
    val features: Features = Features(),
) {
    /** In mock mode the server reads .json samples but not photos. */
    val readsPhotos get() = llmProvider != null && llmProvider != "mock"
}

/** What this server has switched on. An older server says nothing: no new parts, but listening works on the phone alone. */
@Serializable
data class Features(val readAloud: Boolean = true, val publicQa: Boolean = false, val updateNotice: Boolean = false)

/** Beside a fee or law: the last good check of the official page, and a warning while a change waits. */
@Serializable
data class OfficialNote(val checkedBn: String? = null, val changed: Boolean = false, val stale: Boolean = false,
                        val changeBn: String? = null, val staleBn: String? = null)

@Serializable
data class OfficialNotes(val fees: OfficialNote? = null, val law: OfficialNote? = null)

/** One section of the Act, word for word. */
@Serializable
data class LawCard(val section: String = "", val sectionBn: String = "", val title: String = "", val text: String = "",
                   val url: String = "", val act: String? = null)

/** A foreign government's own page. Only a link: the app never asks for a visa number. */
@Serializable
data class CheckLink(val countryBn: String = "", val titleBn: String = "", val noteBn: String = "", val url: String = "", val openedBn: String = "")

@Serializable
data class PublicSource(val n: Int = 0, val title: String = "", val section: String = "", val url: String = "", val label: String = "")

@Serializable
data class PublicQuestion(val id: String = "", val question: String = "", val answer: String = "", val sources: List<PublicSource> = emptyList(),
                          val answeredBn: String = "", val sample: Boolean = false, val official: OfficialNote? = null)

@Serializable
data class PublicTopic(val id: String = "", val label: String = "", val items: List<PublicQuestion> = emptyList())

@Serializable
data class PublicQuestions(val topics: List<PublicTopic> = emptyList(), val sampleLabel: String = "", val disclaimer: String = "")

@Serializable
data class SharedQuestion(val question: String = "", val messageBn: String = "")

/** What the worker agrees to before the first voice note or paper leaves the phone. */
@Serializable
data class Consent(val required: Boolean = false, val version: String = "", val textBn: String = "")

@Serializable
data class Transcript(val text: String = "")

@Serializable
data class Fee(val amountBdt: Double? = null, val paidTo: String? = null)

@Serializable
data class Promise(val source: String? = null, val country: String? = null, val feesPaid: List<Fee> = emptyList())

@Serializable
data class Ref(val title: String? = null, val section: String? = null, val source: String? = null)

@Serializable
data class Flag(
    val ruleId: String = "",
    val severity: String = "info",
    val titleEn: String? = null,
    val titleBn: String = "",
    val promised: String? = null,
    val found: String? = null,
    val source: String? = null,
    val lawBn: String? = null,
    val actionBn: String? = null,
    val refs: List<Ref> = emptyList(),
)

@Serializable
data class CheckResult(
    val transcript: String? = null,
    val promise: Promise = Promise(),
    val flags: List<Flag> = emptyList(),
    val notChecked: List<String> = emptyList(),
    val explanationBn: String = "",
    val recordId: String? = null,
    val recordHash: String? = null,
)

@Serializable
data class Caps(
    val asOf: String? = null,
    val capsBdt: Map<String, Double> = emptyMap(),
    val namesBn: Map<String, String> = emptyMap(),
    val special: Map<String, String> = emptyMap(),
    val sources: Map<String, String> = emptyMap(),
    val officialUrl: String? = null,
    val sourceDateBn: String? = null,
    val verifiedBn: String? = null,
)

@Serializable
data class LegalSource(val title: String = "", val url: String = "")

@Serializable
data class LawLink(val url: String = "", val title: String = "", val checkedBn: String? = null, val changed: Boolean = false)

@Serializable
data class Option(val value: String = "", val label: String = "")

/** The choices, warnings and wording of the complaint form, written on the server (app/complaint.py). */
@Serializable
data class DraftForm(
    val workers: List<Option> = emptyList(),
    val paidTo: List<Option> = emptyList(),
    val methods: List<Option> = emptyList(),
    val receipt: List<Option> = emptyList(),
    val warnings: Map<String, String> = emptyMap(),
    val paymentRule: String = "",
    val paymentRuleUrl: String? = null,
    val filing: String = "",
    val disclaimer: String = "",
)

/** The last days under section 41, worked out by the server. */
@Serializable
data class Deadline(
    val investigationBy: String = "", val investigationByBn: String = "", val investigationLabel: String = "",
    val settleBy: String = "", val settleByBn: String = "", val settleLabel: String = "",
    val approximate: Boolean = false, val passed: List<String> = emptyList(), val noteBn: String = "", val actionBn: String = "",
    val law: LawRef? = null,
)

@Serializable
data class LawRef(val label: String = "", val url: String = "")

@Serializable
data class Legal(val caps: Caps = Caps(), val sources: List<LegalSource> = emptyList(), val laws: Map<String, LawLink> = emptyMap(),
                 val act: LegalSource? = null, val complaint: DraftForm? = null, val official: OfficialNotes = OfficialNotes(),
                 val checkLinks: List<CheckLink> = emptyList())

@Serializable
data class Topic(
    val id: String = "",
    val label: String = "",
    val questions: List<String> = emptyList(),
    val sections: List<String> = emptyList(),
    val sources: List<String> = emptyList(),
)

@Serializable
data class Topics(val topics: List<Topic> = emptyList())

@Serializable
data class AnswerSource(
    val id: String = "",
    val n: Int = 0,
    val title: String? = null,
    val section: String? = null,
    val text: String = "",
    val source: String? = null,
    val label: String? = null,
    val score: Double? = null,
    val bm25: Double? = null,
    val cosine: Double? = null,
    val coverage: Double? = null,
)

@Serializable
data class Compare(val country: String? = null, val capBdt: Double = 0.0, val paidBdt: Double = 0.0, val overBdt: Double? = null)

@Serializable
data class CapRow(val country: String = "", val capBdt: Double = 0.0)

@Serializable
data class Action(val label: String = "", val note: String? = null, val href: String = "")

@Serializable
data class Understood(val country: String? = null, val paidBdt: Double? = null, val addedTerms: List<String> = emptyList())

@Serializable
data class Answer(
    val question: String = "",
    val answer: String = "",
    val mode: String = "",
    val confidence: String = "none",
    val sources: List<AnswerSource> = emptyList(),
    val highlights: Map<String, List<String>> = emptyMap(),
    val compare: Compare? = null,
    val table: List<CapRow>? = null,
    val actions: List<Action> = emptyList(),
    val related: List<String> = emptyList(),
    val understood: Understood = Understood(),
    val law: List<LawCard> = emptyList(),
    val official: OfficialNote? = null,
    val note: String? = null,
    val grounding: String? = null,
    val ms: Double? = null,
)

/** Kept on the phone: nothing about the promise or the papers. */
@Serializable
data class HistoryEntry(val id: String, val time: Long, val critical: Int, val warning: Int, val info: Int)
