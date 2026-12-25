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
val legal get() = Api.parse(Legal.serializer(), fixture("legal"))
val topics get() = Api.parse(Topics.serializer(), fixture("ask_topics")).topics
val content get() = Content.parse(File("src/main/assets/content.json").readText())
