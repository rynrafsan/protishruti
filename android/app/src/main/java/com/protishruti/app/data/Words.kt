package com.protishruti.app.data

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

const val DISCLAIMER = "আইনি তথ্য, আইনি পরামর্শ নয়।"
const val MAX_QUESTION = 500

// ---- numbers -------------------------------------------------------------------------------------

fun bn(value: Any): String = value.toString().map { if (it in '0'..'9') '০' + (it - '0') else it }.joinToString("")

/** 165000 -> "১,৬৫,০০০" (lakh grouping). */
fun money(amount: Double): String {
    val digits = Math.round(amount).toString()
    if (digits.length <= 3) return bn(digits)
    val head = digits.dropLast(3).reversed().chunked(2).joinToString(",").reversed()
    return bn("$head,${digits.takeLast(3)}")
}

/** Reads what a worker types, in Bangla or English digits, with or without commas. */
fun amountFrom(text: String): Double =
    text.substringBefore('.').map { if (it in '০'..'৯') '0' + (it - '০') else it }.filter { it in '0'..'9' }
        .joinToString("").take(12).toDoubleOrNull() ?: 0.0

fun date(time: Long): String = bn(SimpleDateFormat("d MMMM yyyy, HH:mm", Locale.forLanguageTag("bn-BD")).format(Date(time)))

fun asOfDate(iso: String?): String? = iso?.let {
    runCatching {
        bn(SimpleDateFormat("d MMMM yyyy", Locale.forLanguageTag("bn-BD")).format(SimpleDateFormat("yyyy-MM-dd", Locale.US).parse(it)!!))
    }.getOrDefault(bn(it))
}

/** Used until the server has sent its own copy; tests/test_cb_app_text.py keeps the two the same. */
val BUNDLED_CONSENT = Consent(true, "2026-12-25", "যাচাই করার জন্য আপনার দেওয়া ভয়েস নোট, লেখা ও কাগজের ছবি আমরা ব্যবহার করব। পাসপোর্ট, এনআইডি ও ফোন নম্বর আমাদের সার্ভারেই ঢেকে দেওয়া হয়; ঢাকা কপিটি বিশ্লেষণের জন্য বিদেশে থাকা একটি এআই সেবায় যায়। ফলাফল ৩০ দিন এনক্রিপ্ট করে রাখা হয়, তারপর মুছে যায়। যেকোনো সময় ফলাফলের নিচের “রেকর্ড মুছুন” চাপলে আপনার রেকর্ড মুছে দেওয়া হবে।")

/** 2026-12-27 for the server, from the date picker's UTC time. */
fun isoDate(utc: Long): String = SimpleDateFormat("yyyy-MM-dd", Locale.US).apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.format(Date(utc))

fun utcTime(iso: String): Long? = runCatching {
    SimpleDateFormat("yyyy-MM-dd", Locale.US).apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.parse(iso)!!.time
}.getOrNull()

/** The caps in the 2017 order are for male workers. Null: no official cap was found, so nothing is worked out. */
fun capFor(cap: Double, country: String, worker: String): Double? = when {
    worker == "female_domestic" && country == "SA" -> 0.0
    worker.startsWith("female") -> null
    else -> cap
}

// ---- messages --------------------------------------------------------------------------------------

fun Problem.words(): String = when (this) {
    Problem.OFFLINE -> "সার্ভারে পৌঁছানো যায়নি। ইন্টারনেট দেখে আবার চেষ্টা করুন।"
    Problem.TIMEOUT -> "অনেকক্ষণেও উত্তর আসেনি। একটু পরে আবার চেষ্টা করুন।"
    Problem.VOICE_OFF -> "এই সার্ভারে ভয়েস চালু নেই, তাই কথাগুলো লিখে দিন।"
    Problem.VOICE_FAILED -> "ভয়েস নোটটি শুনে লেখা যায়নি। আবার চেষ্টা করুন, বা লিখে দিন।"
    Problem.TOO_LARGE -> "ফাইলটি বেশি বড়। ছোট ভয়েস নোট বা ছবি দিন।"
    Problem.NO_FACTS -> "এই লেখায় যাচাই করার মতো তথ্য পাওয়া যায়নি। দালাল কী কাজ, কোন দেশ আর কত বেতন বলেছে, আর কত টাকা নিয়েছে, তা লিখুন। যেমন: সৌদিতে ড্রাইভারের কাজ, বেতন ৩৫ হাজার টাকা, ৪ লাখ টাকা দিয়েছি। জরুরি হলে ১৬১৩৫ নম্বরে ফোন করুন।"
    Problem.UPSET -> "আপনার রাগ বা কষ্ট হওয়া স্বাভাবিক। দালাল কী কাজ, কোন দেশ আর কত বেতন বলেছে, আর কত টাকা নিয়েছে, তা লিখুন। যেমন: সৌদিতে ড্রাইভারের কাজ, বেতন ৩৫ হাজার টাকা, ৪ লাখ টাকা দিয়েছি। জরুরি হলে ১৬১৩৫ নম্বরে ফোন করুন।"
    Problem.BAD_INPUT -> "সার্ভার এটি পড়তে পারেনি। লেখা আর কাগজ দেখে আবার চেষ্টা করুন।"
    Problem.NOT_FOUND -> "এটি সার্ভারে আর নেই।"
    Problem.SERVER -> "সার্ভারে সমস্যা হয়েছে। একটু পরে আবার চেষ্টা করুন।"
}

fun ImportProblem.words(): String = when (this) {
    ImportProblem.UNREADABLE -> "ফাইলটি খোলা যায়নি। অন্য একটি ফাইল বা ছবি দিন।"
    ImportProblem.TOO_LARGE -> "ফাইলটি বেশি বড়। ছোট একটি ফাইল দিন।"
    ImportProblem.WRONG_TYPE -> "এই ধরনের ফাইল পড়া যায় না। ছবি, PDF বা ভয়েস নোট দিন।"
}

fun severityWord(severity: String) = when (severity) {
    "critical" -> "গুরুতর"
    "warning" -> "সতর্কতা"
    else -> "তথ্য"
}

// ---- check result ------------------------------------------------------------------------------------

class Verdict(val severity: String?, val title: String, val text: String)

/** The website's wording. With no flags it never says the job is fine, only that nothing was found in what was shown. */
fun verdict(flags: List<Flag>): Verdict {
    val critical = flags.count { it.severity == "critical" }
    val warning = flags.count { it.severity == "warning" }
    return when {
        critical > 0 -> Verdict("critical", "${bn(critical)}টি গুরুতর অমিল পাওয়া গেছে", "টাকা দেওয়ার আগে নিচের বিষয়গুলো পরিষ্কার করে নিন।")
        warning > 0 -> Verdict("warning", "${bn(warning)}টি বিষয়ে সতর্ক থাকুন", "বড় অমিল পাওয়া যায়নি, তবে এগুলো যাচাই করা দরকার।")
        else -> Verdict(null, "দেখানো কাগজে অমিল পাওয়া যায়নি", "এর মানে চাকরিটি নিরাপদ, তা নয়। নিচের “যা যাচাই করা যায়নি” অংশটি পড়ুন।")
    }
}

private val PAPERS = mapOf("visa" to "ভিসা", "contract" to "চুক্তিপত্র", "demand_letter" to "ডিমান্ড লেটার",
    "payslip" to "বেতনের স্লিপ", "document" to "একটি কাগজ")
private val NOT_CHECKED = mapOf(
    "Whether the documents are genuine (use the official visa check and the agency registry)" to
        "কাগজগুলো আসল কি না (সরকারি ভিসা যাচাই আর এজেন্সির তালিকা দেখুন)",
    "Real working and living conditions at the employer" to "নিয়োগকর্তার কাছে কাজ ও থাকার আসল অবস্থা",
    "No documents were provided, so nothing could be compared" to "কোনো কাগজ দেওয়া হয়নি, তাই কিছুই মেলানো যায়নি",
)
private val UNREADABLE_ALL = Regex("""Unreadable on (\w+): all fields.*""", RegexOption.DOT_MATCHES_ALL)
private val UNREADABLE = Regex("""Unreadable on (\w+): (.*)""", RegexOption.DOT_MATCHES_ALL)
private val NO_RATE = Regex("""Salary on (\w+) \(no exchange rate for (\w+)\)""")
private val NO_CURRENCY = Regex("""Salary on (\w+) \(currency not clear\)""")
private val SAMPLE_LIST = Regex("""Agency licence (.+) \(only a sample agency list is loaded\)""")

/** The server's fixed English lines in Bangla; any line it does not know is shown as it came. */
fun notCheckedWords(line: String): String {
    NOT_CHECKED[line]?.let { return it }
    fun paper(name: String) = PAPERS[name] ?: name
    UNREADABLE_ALL.matchEntire(line)?.let { return "${paper(it.groupValues[1])}: কিছুই পড়া যায়নি" }
    UNREADABLE.matchEntire(line)?.let { return "${paper(it.groupValues[1])}: এই অংশ পড়া যায়নি: ${it.groupValues[2]}" }
    NO_RATE.matchEntire(line)?.let { return "${paper(it.groupValues[1])}: বেতন মেলানো যায়নি, ${it.groupValues[2]} মুদ্রার দর জানা নেই" }
    NO_CURRENCY.matchEntire(line)?.let { return "${paper(it.groupValues[1])}: বেতন মেলানো যায়নি, কোন দেশের মুদ্রা তা স্পষ্ট নয়" }
    SAMPLE_LIST.matchEntire(line)?.let { return "এজেন্সির লাইসেন্স ${it.groupValues[1]} (সার্ভারে শুধু নমুনা তালিকা আছে; oep.gov.bd-তে মিলিয়ে নিন)" }
    return line
}

fun CheckResult.explanation(): String =
    notChecked.fold(explanationBn) { text, line -> text.replace(line, notCheckedWords(line)) }

/** The same follow-up question as `askForFlag` on the website. */
fun askForFlag(flag: Flag, promise: Promise, names: Map<String, String>): String? {
    val name = names[promise.country]
    val paid = promise.feesPaid.sumOf { it.amountBdt ?: 0.0 }
    return when (flag.ruleId) {
        "R05" -> if (name != null && paid > 0) "$name যেতে ${money(paid)} টাকা দিয়েছি, বেশি হয়েছে?" else "সরকারি খরচের চেয়ে বেশি টাকা নিলে কী করব?"
        "R06" -> "এজেন্সির লাইসেন্স কীভাবে যাচাই করব?"
        "R07" -> "চুক্তিপত্র পাওয়া কি আমার অধিকার?"
        "R01", "R02" -> "ভিসায় লেখা কাজ আর দালালের কথা না মিললে কী করব?"
        "R03" -> "নিয়োগকর্তার নাম ভিসা আর চুক্তিতে আলাদা হলে কী করব?"
        "R04" -> "দালাল যে বেতন বলেছিল চুক্তিতে তার চেয়ে কম, কী করব?"
        "R08" -> "মানবপাচার থেকে কীভাবে সাবধান থাকব?"
        "R10" -> "দালাল বেতন বলেছিল বেশি, কিন্তু এখন কম দেয়, কী করব?"
        "R11" -> "বিদেশে বেতন থেকে অনেক টাকা কেটে নিলে কোথায় যাব?"
        "R12" -> "বিদেশে বেতন না দিলে কোথায় যাব?"
        else -> null
    }
}

// ---- rights answer -----------------------------------------------------------------------------------------

/** (label, colour key) */
fun confidenceWords(a: Answer): Pair<String, String> = when (if (a.mode == "fact") "fact" else a.confidence) {
    "fact" -> "সরকারি তালিকা" to "high"
    "high" -> "সূত্রে মিলেছে" to "high"
    "medium" -> "সূত্রে আংশিক" to "medium"
    "low" -> "ফোনে নিশ্চিত হোন" to "low"
    else -> "তথ্যভান্ডারে নেই" to "none"
}

/** How strongly the sources matched, as the website words it. */
fun matchWords(a: Answer): String? = when (a.confidence) {
    "high" -> "মিল জোরালো"
    "medium" -> "মিল মাঝারি"
    "low" -> "মিল কম, ফোন করে নিশ্চিত হোন"
    else -> null
}

fun modeWords(a: Answer): String = when (a.mode) {
    "fact" -> "সংখ্যাগুলো সরকারি খরচের তালিকা থেকে সরাসরি নেওয়া।"
    "generated" -> "AI উত্তরটি লিখেছে শুধু নিচের সূত্রগুলো থেকে, আর প্রতিটি সংখ্যা সূত্রের সাথে মিলিয়ে দেখা হয়েছে।"
    "extractive" -> "নিচের সূত্রগুলোর সবচেয়ে মিল থাকা বাক্যগুলো হুবহু দেখানো হলো।"
    "law" -> "আইনের লেখা সরকারি ওয়েবসাইট থেকে হুবহু দেখানো হলো।"
    "no_match" -> "যাচাই করা তথ্যভান্ডারে মিল পাওয়া যায়নি, তাই অনুমান করা হয়নি।"
    else -> ""
} + if (a.compare != null) " বেশি দেওয়ার হিসাবটি আপনার বলা টাকা থেকে।" else ""

fun host(url: String): String = runCatching { java.net.URI(url).host.orEmpty().removePrefix("www.") }.getOrDefault("")

// ---- text for sharing ------------------------------------------------------------------------------------------

fun answerShareText(a: Answer): String = buildString {
    append("প্রশ্ন: ${a.question}\n\n${a.answer}")
    val sources = a.sources.filter { !it.source.isNullOrBlank() }
    if (sources.isNotEmpty()) append(sources.joinToString("\n", "\n\nসূত্র:\n") { "[${it.n}] ${it.section.orEmpty()}: ${it.source}" })
    if ("১৬১৩৫" !in a.answer) append("\n\nসাহায্য: প্রবাসবন্ধু ১৬১৩৫ (টোল ফ্রি)")
    if (DISCLAIMER !in a.answer) append("\n\n($DISCLAIMER)")
    append("\n\n— প্রতিশ্রুতি (Protishruti)")
}

/** [recordUrl] only when the worker chose to add it: anyone with the link can open the record. */
fun resultShareText(r: CheckResult, recordUrl: String?): String = buildString {
    val v = verdict(r.flags)
    append("প্রতিশ্রুতি: যাচাইয়ের ফল\n${v.title}।")
    if (v.severity == null) append(" এর মানে চাকরিটি নিরাপদ, তা নয়।")
    val main = r.flags.filter { it.severity != "info" }
    main.take(MAIN_FLAGS).forEach { f ->
        append("\n\n• ${f.titleBn}")
        f.promised?.let { append("\n  যা বলা হয়েছিল: $it") }
        f.found?.let { append("\n  যা পাওয়া গেছে: $it") }
    }
    if (main.size > MAIN_FLAGS) append("\n\nআরও ${bn(main.size - MAIN_FLAGS)}টি বিষয় আছে।")
    append("\n\nযা যাচাই করা যায়নি:")
    r.notChecked.forEach { append("\n- ${notCheckedWords(it)}") }
    append("\n\nসাহায্য: প্রবাসবন্ধু ১৬১৩৫ (টোল ফ্রি), বিদেশ থেকে +৮৮০৯৬১০১০২০৩০")
    recordUrl?.let { append("\n\nরেকর্ড: $it") }
    append("\n\n(প্রোটোটাইপ। $DISCLAIMER)")
}

private const val MAIN_FLAGS = 3
