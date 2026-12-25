package com.protishruti.app.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import com.protishruti.app.R
import com.protishruti.app.Screen
import com.protishruti.app.data.Content

private val TABS = listOf(
    Triple(Screen.HOME, "হোম", Icons.Home), Triple(Screen.CHECK, "যাচাই", Icons.Check), Triple(Screen.ASK, "প্রশ্ন", Icons.Ask),
    Triple(Screen.RIGHTS, "অধিকার", Icons.Scales), Triple(Screen.HELP, "সাহায্য", Icons.Help),
)

private fun title(screen: Screen) = when (screen) {
    Screen.HOME -> "প্রতিশ্রুতি"
    Screen.CHECK -> "যাচাই"
    Screen.ASK -> "প্রশ্ন"
    Screen.RIGHTS -> "অধিকার"
    Screen.HELP -> "সাহায্য"
    Screen.RESULT -> "ফলাফল"
    Screen.RECORD -> "রেকর্ড"
    Screen.FEES -> "খরচের হিসাব"
    Screen.CHANNELS -> "WhatsApp ও imo"
    Screen.HISTORY -> "আগের যাচাই"
    Screen.SAFETY -> "নিরাপত্তা ও পরিচিতি"
    Screen.SHARED -> "দেখে নিন"
    Screen.COMPLAINT -> "অভিযোগের খসড়া"
    Screen.DRAFT -> "অভিযোগের খসড়া"
    Screen.EVERYONE -> "সবার প্রশ্ন"
}

/** Labels in the bars may grow, but not so far that five of them no longer fit on a small phone. */
@Composable
private fun LimitedFont(max: Float, content: @Composable () -> Unit) {
    val d = LocalDensity.current
    CompositionLocalProvider(LocalDensity provides Density(d.density, minOf(d.fontScale, max)), content = content)
}

@Composable
fun Frame(screen: Screen, canGoBack: Boolean, onBack: () -> Unit, open: (Screen) -> Unit, content: @Composable () -> Unit) {
    val sides = WindowInsets.safeDrawing
    Scaffold(
        containerColor = Ink.paper,
        contentWindowInsets = sides.only(WindowInsetsSides.Horizontal),
        topBar = {
            Row(Modifier.fillMaxWidth().background(Ink.darkGreen).windowInsetsPadding(sides.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal))
                .heightIn(min = 60.dp).padding(horizontal = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                if (canGoBack) IconButton(onBack, Modifier.size(48.dp)) { Icon(Icons.Back, "পেছনে যান", tint = Color.White) }
                else Image(painterResource(R.mipmap.ic_mark), null, Modifier.padding(start = 6.dp).size(40.dp))
                LimitedFont(1.5f) {
                    Text(title(screen), Modifier.padding(start = 10.dp, end = 10.dp).semantics { heading() }, Color.White, maxLines = 1,
                        overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.headlineSmall)
                }
            }
        },
        bottomBar = {
            Row(Modifier.fillMaxWidth().background(Color.White).windowInsetsPadding(sides.only(WindowInsetsSides.Bottom + WindowInsetsSides.Horizontal))) {
                TABS.forEach { (tab, label, icon) -> Tab(icon, label, tab == screen, Modifier.weight(1f)) { open(tab) } }
            }
        },
    ) { inner -> Box(Modifier.fillMaxSize().padding(inner).consumeWindowInsets(inner).imePadding()) { content() } }
}

@Composable
private fun Tab(icon: ImageVector, label: String, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val color = if (selected) Ink.green else Ink.muted
    Column(modifier.selectable(selected, role = Role.Tab, onClick = onClick).heightIn(min = 60.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.fillMaxWidth().padding(horizontal = 10.dp).heightIn(min = 3.dp).background(if (selected) Ink.green else Color.Transparent)) // not by colour alone
        Icon(icon, null, Modifier.padding(top = 6.dp).size(24.dp), color)
        LimitedFont(1.3f) { Text(label, Modifier.padding(bottom = 4.dp), color, maxLines = 1, softWrap = false, style = MaterialTheme.typography.labelSmall) }
    }
}

/** Shown once, before anything else. */
@Composable
fun NoticeScreen(content: Content, onAccept: () -> Unit) = Scaffold(containerColor = Ink.darkGreen) { inner ->
    Column(Modifier.fillMaxSize().padding(inner).verticalScroll(rememberScrollState()).padding(24.dp), Arrangement.spacedBy(18.dp)) {
        Image(painterResource(R.mipmap.ic_mark), null, Modifier.size(72.dp))
        Heading("প্রতিশ্রুতি", color = Color.White)
        Body(content.hero.lede, Ink.onDark)
        PrototypeNotice(content.notice)
        Card { (content.safety.items.firstOrNull { "নিরাপদ" in it.title } ?: content.safety.items.first()).let { Title(it.title); Body(it.text) } }
        Card { Title("সবসময় বিনা খরচে"); Body("কোনো অ্যাকাউন্ট বা টাকা লাগে না।") }
        Act(Icons.Next, "বুঝেছি, শুরু করুন", onAccept, Modifier.fillMaxWidth(), Look.GOLD)
    }
}
