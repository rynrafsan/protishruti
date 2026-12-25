package com.protishruti.app.data

import android.content.Context
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/** assets/content.json: the website's own text, word for word, so it works offline and is reviewed in one place. */
@Serializable
data class Content(
    val hero: Hero, val notice: String, val why: Why, val gap: Gap, val journey: Journey, val rights: Rights,
    val legalReview: String, val fees: TitleText, val ask: AskText, val everyone: TitleText, val checkLinks: TitleText, val help: Help, val whatsapp: WhatsApp,
    val safety: Safety, val rulesDecide: TitleText, val about: About, val samples: List<Sample>,
) {
    @Serializable data class TitleText(val title: String, val text: String)
    @Serializable data class Hero(val title: String, val lede: String)
    @Serializable data class Why(val title: String, val text: String, val rows: List<WhyRow>)
    @Serializable data class WhyRow(val what: String, val alone: String, val with: String)
    @Serializable data class Gap(val title: String, val text: String, val rows: List<GapRow>, val capLabel: String,
                                 val paidLabel: String, val source: String, val links: List<LegalSource>)
    @Serializable data class GapRow(val country: String, val times: String, val cap: Int, val paid: Int)
    @Serializable data class Journey(val title: String, val text: String, val stages: List<Stage>)
    @Serializable data class Stage(val n: String, val name: String, val `when`: String, val rules: List<Rule>)
    @Serializable data class Rule(val id: String, val text: String)
    @Serializable data class Rights(val title: String, val text: String, val laws: List<Law>)
    @Serializable data class Law(val unit: String, val number: String, val title: String, val text: String, val uses: String)
    @Serializable data class AskText(val title: String, val text: String, val howTitle: String, val how: List<String>,
                                     val stats: List<Stat>, val fine: String)
    @Serializable data class Stat(val value: String, val label: String)
    @Serializable data class Help(val title: String, val text: String, val emergency: String, val lanes: List<Lane>, val reality: String)
    @Serializable data class Lane(val title: String, val text: String, val steps: List<Step>)
    @Serializable data class Step(val title: String, val text: String, val call: CallTo? = null, val tag: String? = null, val draft: String? = null)
    @Serializable data class CallTo(val number: String, val label: String, val note: String? = null)
    @Serializable data class WhatsApp(val title: String, val text: String, val steps: List<TitleText>, val pilot: String)
    @Serializable data class Safety(val title: String, val text: String, val items: List<TitleText>)
    @Serializable data class About(val disclaimer: String, val team: String)
    @Serializable data class Sample(val label: String, val text: String)

    companion object {
        private val json = Json { ignoreUnknownKeys = true }
        fun parse(text: String): Content = json.decodeFromString(serializer(), text)
        fun load(context: Context): Content = parse(context.assets.open("content.json").bufferedReader().use { it.readText() })
    }
}
