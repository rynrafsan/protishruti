package com.protishruti.app

import com.protishruti.app.data.Answer
import com.protishruti.app.data.Api
import com.protishruti.app.data.CheckResult
import com.protishruti.app.data.Content
import com.protishruti.app.data.Legal
import com.protishruti.app.data.Topics
import java.io.File

/** Real server replies from android-kit/fixtures. */
fun fixture(name: String): String = object {}.javaClass.getResource("/$name.json")!!.readText()
fun checkResult(name: String) = Api.parse(CheckResult.serializer(), fixture(name))
fun answer(name: String) = Api.parse(Answer.serializer(), fixture(name))
val deadline get() = Api.parse(com.protishruti.app.data.Deadline.serializer(), fixture("deadline"))
/** /api/legal as the first server version sent it: the app must keep reading it. */
val legal get() = Api.parse(Legal.serializer(), fixture("legal_first_version"))
/** /api/legal today: 17 countries, law links and the complaint form. */
val legalNow get() = Api.parse(Legal.serializer(), fixture("legal"))
val questions get() = Api.parse(com.protishruti.app.data.PublicQuestions.serializer(), fixture("questions"))
val topics get() = Api.parse(Topics.serializer(), fixture("ask_topics")).topics
val content get() = Content.parse(File("src/main/assets/content.json").readText())
