package com.protishruti.app.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.pdf.PdfRenderer
import android.media.ExifInterface
import android.net.Uri
import android.os.ParcelFileDescriptor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import java.io.File
import java.io.IOException
import java.util.UUID
import kotlin.math.max
import kotlin.math.roundToInt

enum class FileKind { IMAGE, PDF, AUDIO, JSON, UNKNOWN }

/** Work out the type from the first bytes: names and MIME types from other apps are often wrong. */
fun sniff(head: ByteArray): Pair<FileKind, String> {
    fun at(offset: Int, text: String) =
        head.size >= offset + text.length && text.indices.all { head[offset + it] == text[it].code.toByte() }
    fun byte(i: Int) = if (i < head.size) head[i].toInt() and 0xFF else -1
    val brand = if (at(4, "ftyp") && head.size >= 12) String(head, 8, 4, Charsets.ISO_8859_1) else ""
    return when {
        byte(0) == 0xFF && byte(1) == 0xD8 -> FileKind.IMAGE to "jpg"
        at(1, "PNG") -> FileKind.IMAGE to "png"
        at(0, "GIF8") -> FileKind.IMAGE to "gif"
        at(0, "RIFF") && at(8, "WEBP") -> FileKind.IMAGE to "webp"
        brand in setOf("heic", "heix", "mif1", "msf1", "avif") -> FileKind.IMAGE to "heic"
        at(0, "%PDF") -> FileKind.PDF to "pdf"
        at(0, "OggS") -> FileKind.AUDIO to "ogg" // WhatsApp voice notes (.opus) are Ogg files
        at(0, "RIFF") && at(8, "WAVE") -> FileKind.AUDIO to "wav"
        at(0, "fLaC") -> FileKind.AUDIO to "flac"
        at(0, "ID3") -> FileKind.AUDIO to "mp3"
        byte(0) == 0xFF && byte(1) and 0xF6 == 0xF0 -> FileKind.UNKNOWN to "aac" // raw AAC: not accepted by the speech service
        byte(0) == 0xFF && byte(1) and 0xE0 == 0xE0 -> FileKind.AUDIO to "mp3"
        byte(0) == 0x1A && byte(1) == 0x45 && byte(2) == 0xDF && byte(3) == 0xA3 -> FileKind.AUDIO to "webm"
        brand.startsWith("3g") -> FileKind.UNKNOWN to "3gp"
        brand.isNotEmpty() -> FileKind.AUDIO to "m4a"
        String(head, Charsets.UTF_8).trimStart('\uFEFF', ' ', '\n', '\r', '\t').startsWith("{") -> FileKind.JSON to "json"
        else -> FileKind.UNKNOWN to "bin"
    }
}

private val MIME = mapOf(
    "jpg" to "image/jpeg", "json" to "application/json", "ogg" to "audio/ogg", "wav" to "audio/wav", "flac" to "audio/flac",
    "mp3" to "audio/mpeg", "webm" to "audio/webm", "m4a" to "audio/mp4",
)

/** A file in this app's cache, already in the form that will be sent. */
@Serializable
data class Attachment(val id: String, val path: String, val kind: FileKind, val label: String) {
    val file get() = File(path)

    /** Sent under a neutral name: the original file name may hold a passport number. */
    fun upload(role: String): Upload {
        val ext = file.extension
        return Upload(file, "$role.$ext", MIME[ext] ?: "application/octet-stream")
    }
}

enum class ImportProblem { UNREADABLE, TOO_LARGE, WRONG_TYPE }

class ImportException(val problem: ImportProblem) : IOException(problem.name)

/** [pagesLeftOut] is true when only the first pages of a long PDF were taken. */
class Imported(val attachments: List<Attachment>, val pagesLeftOut: Boolean = false)

class Files(private val context: Context) {
    private val dir get() = File(context.cacheDir, "check").apply { mkdirs() }
    private val cameraDir get() = File(context.cacheDir, "camera").apply { mkdirs() }

    fun newRecording() = File(dir, "${UUID.randomUUID()}.m4a")
    fun newPhoto() = File(cameraDir, "${UUID.randomUUID()}.jpg")
    fun recording(file: File) = Attachment(file.nameWithoutExtension, file.path, FileKind.AUDIO, "ভয়েস নোট")

    /** Copy the file into the cache at once (the sender may withdraw access), then make it ready to send. */
    suspend fun bringIn(uri: Uri): Imported = withContext(Dispatchers.IO) {
        val raw = File(dir, "${UUID.randomUUID()}.raw")
        try {
            copy(uri, raw)
            prepare(raw)
        } finally {
            raw.delete()
        }
    }

    suspend fun bringInPhoto(photo: File): Imported = withContext(Dispatchers.IO) {
        try { prepare(photo) } finally { photo.delete() }
    }

    fun delete(items: Collection<Attachment>) = items.forEach { it.file.delete() }

    /** Remove copies left behind by an earlier run. Called before anything new is copied in. */
    fun sweep() = listOf(dir, cameraDir).flatMap { it.listFiles().orEmpty().toList() }.forEach { it.delete() }

    private fun copy(uri: Uri, to: File) {
        try {
            val input = context.contentResolver.openInputStream(uri) ?: throw ImportException(ImportProblem.UNREADABLE)
            input.use { source ->
                to.outputStream().use { out ->
                    val buffer = ByteArray(64 * 1024)
                    var total = 0L
                    while (true) {
                        val n = source.read(buffer)
                        if (n < 0) break
                        total += n
                        if (total > MAX_BYTES) throw ImportException(ImportProblem.TOO_LARGE)
                        out.write(buffer, 0, n)
                    }
                    if (total == 0L) throw ImportException(ImportProblem.UNREADABLE)
                }
            }
        } catch (e: ImportException) {
            throw e
        } catch (e: Exception) { // SecurityException, FileNotFoundException, or anything a broken provider throws
            throw ImportException(ImportProblem.UNREADABLE)
        }
    }

    private fun prepare(raw: File): Imported {
        if (raw.length() == 0L) throw ImportException(ImportProblem.UNREADABLE)
        val head = raw.inputStream().use { input -> ByteArray(64).let { it.copyOf(max(0, input.read(it))) } }
        val (kind, ext) = sniff(head)
        return try {
            when (kind) {
                FileKind.IMAGE -> Imported(listOf(photo(raw)))
                FileKind.PDF -> pdf(raw)
                FileKind.AUDIO -> {
                    if (ext == "m4a" && hasVideo(raw)) throw ImportException(ImportProblem.WRONG_TYPE) // a video, not a voice note
                    if (raw.length() > MAX_AUDIO) throw ImportException(ImportProblem.TOO_LARGE)
                    Imported(listOf(keep(raw, kind, ext, "ভয়েস নোট")))
                }
                FileKind.JSON -> Imported(listOf(keep(raw, kind, ext, "নমুনা .json")))
                FileKind.UNKNOWN -> throw ImportException(ImportProblem.WRONG_TYPE)
            }
        } catch (e: ImportException) {
            throw e
        } catch (e: Exception) { // damaged image, locked PDF
            throw ImportException(ImportProblem.UNREADABLE)
        } catch (e: OutOfMemoryError) {
            throw ImportException(ImportProblem.TOO_LARGE)
        }
    }

    private fun hasVideo(file: File): Boolean = runCatching {
        val tracks = android.media.MediaExtractor()
        try {
            tracks.setDataSource(file.path)
            (0 until tracks.trackCount).any { tracks.getTrackFormat(it).getString(android.media.MediaFormat.KEY_MIME)?.startsWith("video/") == true }
        } finally {
            tracks.release()
        }
    }.getOrDefault(false)

    private fun keep(raw: File, kind: FileKind, ext: String, label: String): Attachment {
        val id = UUID.randomUUID().toString()
        val file = File(dir, "$id.$ext")
        raw.copyTo(file)
        return Attachment(id, file.path, kind, label)
    }

    private fun photo(raw: File): Attachment {
        val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        raw.inputStream().use { BitmapFactory.decodeStream(it, null, size) }
        if (size.outWidth <= 0) throw ImportException(ImportProblem.UNREADABLE)
        var sample = 1
        while (max(size.outWidth, size.outHeight) / (sample * 2) >= MAX_SIDE) sample *= 2
        val decoded = raw.inputStream().use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample }) }
            ?: throw ImportException(ImportProblem.UNREADABLE)
        val scale = minOf(1f, MAX_SIDE.toFloat() / max(decoded.width, decoded.height))
        val matrix = Matrix().apply { postScale(scale, scale); postConcat(rotation(raw)) }
        val turned = Bitmap.createBitmap(decoded, 0, 0, decoded.width, decoded.height, matrix, true)
        return jpeg(turned, "ছবি")
    }

    private fun rotation(file: File): Matrix {
        val tag = runCatching {
            file.inputStream().use { ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL) }
        }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)
        return Matrix().apply {
            when (tag) {
                ExifInterface.ORIENTATION_ROTATE_90 -> postRotate(90f)
                ExifInterface.ORIENTATION_ROTATE_180 -> postRotate(180f)
                ExifInterface.ORIENTATION_ROTATE_270 -> postRotate(270f)
                ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> postScale(-1f, 1f)
                ExifInterface.ORIENTATION_FLIP_VERTICAL -> postScale(1f, -1f)
                ExifInterface.ORIENTATION_TRANSPOSE -> { postRotate(90f); postScale(-1f, 1f) }
                ExifInterface.ORIENTATION_TRANSVERSE -> { postRotate(270f); postScale(-1f, 1f) }
            }
        }
    }

    /** The server cannot read PDFs, so each page is sent as a photo. */
    private fun pdf(raw: File): Imported =
        ParcelFileDescriptor.open(raw, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
            PdfRenderer(fd).use { doc ->
                if (doc.pageCount == 0) throw ImportException(ImportProblem.UNREADABLE)
                val pages = (0 until minOf(doc.pageCount, MAX_PAGES)).map { i ->
                    doc.openPage(i).use { page ->
                        val scale = MAX_SIDE.toFloat() / max(page.width, page.height)
                        val bitmap = Bitmap.createBitmap(max(1, (page.width * scale).roundToInt()),
                            max(1, (page.height * scale).roundToInt()), Bitmap.Config.ARGB_8888)
                        bitmap.eraseColor(Color.WHITE)
                        page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                        jpeg(bitmap, "PDF পাতা ${bn(i + 1)}")
                    }
                }
                Imported(pages, pagesLeftOut = doc.pageCount > MAX_PAGES)
            }
        }

    private fun jpeg(bitmap: Bitmap, label: String): Attachment {
        val id = UUID.randomUUID().toString()
        val file = File(dir, "$id.jpg")
        val opaque = if (bitmap.hasAlpha()) {
            Bitmap.createBitmap(bitmap.width, bitmap.height, Bitmap.Config.ARGB_8888).also {
                it.eraseColor(Color.WHITE)
                Canvas(it).drawBitmap(bitmap, 0f, 0f, null)
            }
        } else bitmap
        file.outputStream().use { opaque.compress(Bitmap.CompressFormat.JPEG, 85, it) }
        return Attachment(id, file.path, FileKind.IMAGE, label)
    }

    companion object {
        const val MAX_SIDE = 1600
        const val MAX_PAGES = 3
        const val MAX_AUDIO = 25L * 1024 * 1024
        const val MAX_BYTES = 60L * 1024 * 1024
    }
}
