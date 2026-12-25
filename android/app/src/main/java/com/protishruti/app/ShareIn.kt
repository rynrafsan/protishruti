package com.protishruti.app

import android.content.ContentResolver
import android.content.Intent
import android.net.Uri
import androidx.core.content.IntentCompat

/** What another app sent. Nothing here is uploaded: it goes to a review screen first. */
class SharedIn(val text: String?, val uris: List<Uri>) {
    val isEmpty get() = text.isNullOrBlank() && uris.isEmpty()
}

const val MAX_FILES = 8
const val MAX_TEXT = 5000

/** Null when the intent is not a share. Only content:// links from other apps are accepted. */
fun sharedIn(intent: Intent?, ownPackage: String): SharedIn? {
    if (intent == null || intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0) return null
    if (intent.action != Intent.ACTION_SEND && intent.action != Intent.ACTION_SEND_MULTIPLE) return null
    return runCatching {
        val uris = if (intent.action == Intent.ACTION_SEND) {
            listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
        } else {
            IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty().filterNotNull()
        }
        SharedIn(
            text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()?.trim()?.take(MAX_TEXT)?.ifEmpty { null },
            uris = uris.filter { it.scheme == ContentResolver.SCHEME_CONTENT && it.authority?.startsWith(ownPackage) != true }.distinct(),
        )
    }.getOrElse { SharedIn(null, emptyList()) } // a broken extra from another app must not crash this one
}
