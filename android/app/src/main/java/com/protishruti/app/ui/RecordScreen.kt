package com.protishruti.app.ui

import android.annotation.SuppressLint
import android.content.Context
import android.print.PrintAttributes
import android.print.PrintManager
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.protishruti.app.data.ApiException
import com.protishruti.app.data.Problem
import com.protishruti.app.data.words
import java.io.ByteArrayInputStream

/** The server's printable page, with printing (or saving as PDF) through Android. */
@Composable
fun RecordScreen(id: String, baseUrl: String, opening: String = "রেকর্ড খোলা হচ্ছে…", load: suspend (String) -> String) {
    val context = LocalContext.current
    var html by remember(id) { mutableStateOf<String?>(null) }
    var problem by remember(id) { mutableStateOf<Problem?>(null) }
    var attempt by remember(id) { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<WebView?>(null) }
    var ready by remember(id) { mutableStateOf(false) } // printing an unfinished page gives a blank sheet

    LaunchedEffect(id, attempt) {
        problem = null
        try { html = withoutButtons(load(id)) } catch (e: ApiException) { problem = e.problem }
    }
    val page = html
    if (page == null) Page {
        item {
            when (problem) {
                null -> Working(opening, null, null)
                Problem.NOT_FOUND -> Card(border = Ink.violet) {
                    Heading("রেকর্ডটি সার্ভারে আর নেই", small = true)
                    Body("পরীক্ষামূলক সার্ভার চালু-বন্ধ হলে পুরনো রেকর্ড মুছে যায়। দরকার হলে যাচাইটি আবার করুন, আর তখনই PDF করে রাখুন।")
                    Small("রেকর্ড আইডি: $id")
                }
                else -> Card(border = Ink.red) {
                    Body(problem!!.words())
                    Act(Icons.Refresh, "আবার চেষ্টা করুন", { attempt++ })
                }
            }
        }
    } else Column(Modifier.fillMaxSize()) {
        Act(Icons.Print, "প্রিন্ট বা PDF সেভ করুন", { view?.let { print(context, it, id) } }, Modifier.fillMaxWidth().padding(12.dp), Look.MAIN, ready)
        AndroidView({ recordView(it) { ready = true } }, Modifier.weight(1f).fillMaxWidth()) {
            view = it
            if (it.tag != page) { it.tag = page; it.loadDataWithBaseURL("$baseUrl/", page, "text/html", "utf-8", null) }
        }
    }
}

/** The page's own print button needs JavaScript, which is off here. */
fun withoutButtons(html: String) = html.replace(Regex("""<div class="actions[^"]*">.*?</div>""", RegexOption.DOT_MATCHES_ALL), "")

@SuppressLint("SetJavaScriptEnabled")
private fun recordView(context: Context, onLoaded: () -> Unit) = WebView(context).apply {
    settings.javaScriptEnabled = false
    settings.allowFileAccess = false
    settings.allowContentAccess = false
    settings.builtInZoomControls = true
    settings.displayZoomControls = false
    webViewClient = object : WebViewClient() {
        /** Only our own server: the page's web fonts would tell a third party that a record was opened. */
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
            val own = request.url.host == android.net.Uri.parse(com.protishruti.app.BuildConfig.BASE_URL).host
            return if (own || request.url.scheme == "data") null else WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))
        }

        override fun onPageFinished(view: WebView, url: String?) = onLoaded()

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (request.hasGesture()) view.context.browse(request.url.toString()) // the official law pages open in the browser
            return true
        }
    }
}

private fun print(context: Context, view: WebView, id: String) {
    val name = "Protishruti-$id"
    (context.getSystemService(Context.PRINT_SERVICE) as PrintManager)
        .print(name, view.createPrintDocumentAdapter(name), PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build())
}
