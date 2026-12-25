package com.protishruti.app

import android.app.Application
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Looper
import androidx.lifecycle.SavedStateHandle
import androidx.test.core.app.ApplicationProvider
import com.protishruti.app.data.FileKind
import com.protishruti.app.data.Files
import com.protishruti.app.data.ImportException
import com.protishruti.app.data.ImportProblem
import com.protishruti.app.data.sniff
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ShareInTest {
    private val app = ApplicationProvider.getApplicationContext<App>()
    private val own = app.packageName

    private fun uri(name: String, bytes: ByteArray) = Uri.parse("content://other.app/$name").also {
        shadowOf(app.contentResolver).registerInputStreamSupplier(it) { ByteArrayInputStream(bytes) }
    }

    private fun jpeg(w: Int, h: Int) = ByteArrayOutputStream().also {
        Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).compress(Bitmap.CompressFormat.JPEG, 80, it)
    }.toByteArray()

    private val ogg = "OggS".toByteArray() + ByteArray(100)

    @Test fun parsesTextOneFileAndMany() {
        assertNull(sharedIn(Intent(Intent.ACTION_MAIN), own))
        assertNull(sharedIn(null, own))
        assertEquals("কথা", sharedIn(Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, " কথা "), own)!!.text)
        val a = Uri.parse("content://x/1"); val b = Uri.parse("content://x/2")
        assertEquals(listOf(a), sharedIn(Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, a), own)!!.uris)
        val many = Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, arrayListOf(a, b, a))
        assertEquals(listOf(a, b), sharedIn(many, own)!!.uris)
    }

    @Test fun refusesLinksIntoThisAppAndReplaysFromRecents() {
        for (bad in listOf("file:///data/data/$own/files/x", "content://$own.files/camera/x", "http://x/y")) {
            assertTrue(bad, sharedIn(Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, Uri.parse(bad)), own)!!.isEmpty)
        }
        val replay = Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, "x").addFlags(Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)
        assertNull(sharedIn(replay, own))
        assertTrue(sharedIn(Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, "not a uri"), own)!!.isEmpty)
    }

    @Test fun findsTheTypeFromTheContent() {
        fun kind(vararg b: Int) = sniff(ByteArray(b.size) { b[it].toByte() } + ByteArray(20))
        assertEquals(FileKind.IMAGE to "jpg", kind(0xFF, 0xD8, 0xFF))
        assertEquals(FileKind.AUDIO to "ogg", sniff(ogg))
        assertEquals(FileKind.AUDIO to "m4a", sniff(ByteArray(4) + "ftypM4A ".toByteArray()))
        assertEquals(FileKind.IMAGE to "heic", sniff(ByteArray(4) + "ftypheic".toByteArray()))
        assertEquals(FileKind.AUDIO to "mp3", kind(0xFF, 0xFB)); assertEquals(FileKind.UNKNOWN, kind(0xFF, 0xF1).first)
        assertEquals(FileKind.PDF, sniff("%PDF-1.7".toByteArray()).first)
        assertEquals(FileKind.JSON, sniff(" {\"source\"".toByteArray()).first)
        assertEquals(FileKind.UNKNOWN, sniff("#!AMR\n".toByteArray()).first); assertEquals(FileKind.UNKNOWN, sniff(ByteArray(0)).first)
    }

    @Test fun shrinksPhotosAndNamesFilesNeutrally() = runBlocking {
        val photo = app.files.bringIn(uri("A01234567.png", jpeg(3200, 1200))).attachments.single()
        val size = File(photo.path).inputStream().use { android.graphics.BitmapFactory.decodeStream(it) }
        assertEquals(1600, size.width); assertEquals(600, size.height)
        assertEquals("document-1.jpg", photo.upload("document-1").name)
        val voice = app.files.bringIn(uri("PTT-1.opus", ogg)).attachments.single()
        assertEquals("voice-note.ogg", voice.upload("voice-note").name)
        assertEquals("only the prepared files stay", setOf(photo.path, voice.path), File(app.cacheDir, "check").listFiles()!!.map { it.path }.toSet())
        app.files.sweep()
        assertEquals(0, File(app.cacheDir, "check").listFiles()!!.size)
    }

    @Test fun badFilesGiveAReason() = runBlocking {
        fun problem(u: Uri) = runBlocking { try { app.files.bringIn(u); null } catch (e: ImportException) { e.problem } }
        assertEquals(ImportProblem.UNREADABLE, problem(uri("empty", ByteArray(0))))
        assertEquals(ImportProblem.WRONG_TYPE, problem(uri("x.zip", "PK\u0003\u0004zip".toByteArray())))
        assertEquals(ImportProblem.TOO_LARGE, problem(uri("long.ogg", "OggS".toByteArray() + ByteArray((Files.MAX_AUDIO + 1).toInt()))))
        val gone = Uri.parse("content://other.app/gone")
        shadowOf(app.contentResolver).registerInputStreamSupplier(gone) { throw IOException("gone") }
        assertEquals(ImportProblem.UNREADABLE, problem(gone))
        assertEquals("nothing is left behind", 0, File(app.cacheDir, "check").listFiles().orEmpty().size)
    }

    private fun settle(done: () -> Boolean) {
        val end = System.currentTimeMillis() + 10_000
        while (!done() && System.currentTimeMillis() < end) { shadowOf(Looper.getMainLooper()).idle(); Thread.sleep(20) }
        assertTrue(done())
    }

    @Test fun sharedThingsWaitForReviewThenJoinTheCheck() {
        val model = AppModel(app as Application, SavedStateHandle())
        model.receive(SharedIn("বেতন ৩৫ হাজার", listOf(uri("1", jpeg(50, 50)), uri("2", ogg), uri("3", ByteArray(0)))))
        assertEquals(Screen.SHARED.name, model.screens.value.last())
        settle { !model.receiving.value }
        assertEquals(3, model.inbox.value.items.size); assertEquals(1, model.inbox.value.problems.size)
        // a second share while the first is on screen is added, and the newest voice note wins
        model.receive(SharedIn(null, listOf(uri("4", ogg))))
        settle { !model.receiving.value }
        assertEquals(3, model.inbox.value.items.size)
        model.inbox.value.items.first { it.file?.kind == FileKind.IMAGE }.let { model.setPayslip(it.id, true) }

        val check = CheckModel(app as Application, SavedStateHandle())
        check.setTranscript("আগের লেখা")
        check.addShared(model.takeShared())
        assertEquals("আগের লেখা\nবেতন ৩৫ হাজার", check.form.value.transcript)
        assertNotNull(check.form.value.audio)
        assertEquals(1, check.form.value.payslips.size); assertEquals(0, check.form.value.documents.size)
        assertTrue(model.inbox.value.items.isEmpty())
        assertNull("nothing was sent", check.busy.value)
    }

    @Test fun askingFromAResultKeepsTheResult() {
        val model = AppModel(app as Application, SavedStateHandle())
        model.open(Screen.CHECK); model.open(Screen.RESULT); model.push(Screen.ASK)
        assertEquals(Screen.ASK.name, model.screens.value.last())
        model.back()
        assertEquals(Screen.RESULT.name, model.screens.value.last())
    }

    @Test fun leavingTheReviewDropsWhatWasShared() {
        val model = AppModel(app as Application, SavedStateHandle())
        model.receive(SharedIn("কথা", listOf(uri("9", jpeg(40, 40)))))
        settle { !model.receiving.value }
        assertEquals(2, model.inbox.value.items.size)
        model.open(Screen.HOME); model.dropShared()
        assertTrue(model.inbox.value.items.isEmpty())
        assertEquals(0, File(app.cacheDir, "check").listFiles().orEmpty().size)
    }

    @Test fun formSurvivesARestart() {
        val saved = SavedStateHandle()
        CheckModel(app as Application, saved).setTranscript("কথা")
        assertEquals("কথা", CheckModel(app as Application, saved).form.value.transcript)
    }
}
