package com.protishruti.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.protishruti.app.R

/** The website's colours. */
object Ink {
    val green = Color(0xFF0E4B3B)
    val darkGreen = Color(0xFF0A3A2E)
    val paper = Color(0xFFEAF0EC)
    val sheet = Color(0xFFF8FAF7)
    val text = Color(0xFF1F2D28)
    val muted = Color(0xFF586A63)
    val line = Color(0xFFCAD6CF)
    val gold = Color(0xFFC8A456)
    val red = Color(0xFFC0262D)
    val violet = Color(0xFF5D3A9B)
    val onDark = Color(0xFFCFE1D8)
}

private val Hind = FontFamily(
    Font(R.font.hind_regular), Font(R.font.hind_semibold, FontWeight.SemiBold), Font(R.font.hind_bold, FontWeight.Bold),
)
private val Tiro = FontFamily(Font(R.font.tiro_regular))

private fun body(size: Int, line: Int, weight: FontWeight = FontWeight.Normal) =
    TextStyle(fontFamily = Hind, fontSize = size.sp, lineHeight = line.sp, fontWeight = weight)

private fun heading(size: Int, line: Int) = TextStyle(fontFamily = Tiro, fontSize = size.sp, lineHeight = line.sp)

private val type = Typography(
    displayLarge = heading(34, 46), displayMedium = heading(30, 42), displaySmall = heading(28, 40),
    headlineLarge = heading(28, 40), headlineMedium = heading(24, 35), headlineSmall = heading(21, 31),
    titleLarge = heading(20, 30), titleMedium = body(17, 26, FontWeight.Bold), titleSmall = body(15, 23, FontWeight.SemiBold),
    bodyLarge = body(17, 27), bodyMedium = body(16, 25), bodySmall = body(14, 21),
    labelLarge = body(17, 25, FontWeight.SemiBold), labelMedium = body(14, 20, FontWeight.SemiBold), labelSmall = body(13, 18, FontWeight.SemiBold),
)

private val colors = lightColorScheme(
    primary = Ink.green, onPrimary = Color.White, primaryContainer = Color(0xFFD5E5DC), onPrimaryContainer = Ink.darkGreen,
    secondary = Ink.gold, onSecondary = Ink.darkGreen, secondaryContainer = Color(0xFFD5E5DC), onSecondaryContainer = Ink.darkGreen,
    background = Ink.paper, onBackground = Ink.text, surface = Ink.sheet, onSurface = Ink.text,
    surfaceVariant = Ink.paper, onSurfaceVariant = Ink.muted, outline = Ink.muted, outlineVariant = Ink.line,
    surfaceContainer = Ink.sheet, surfaceContainerHigh = Ink.sheet, surfaceContainerHighest = Ink.sheet, surfaceContainerLow = Ink.sheet,
    error = Ink.red, onError = Color.White,
)

@Composable
fun ProtishrutiTheme(content: @Composable () -> Unit) = MaterialTheme(colors, typography = type, content = content)
