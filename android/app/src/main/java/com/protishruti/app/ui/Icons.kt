package com.protishruti.app.ui

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp

/** Line icons on a 24 x 24 grid, drawn here so that no icon library is needed. */
object Icons {
    private fun icon(path: String) = lazy {
        ImageVector.Builder("icon", 24.dp, 24.dp, 24f, 24f).addPath(
            addPathNodes(path), stroke = SolidColor(Color.Black), strokeLineWidth = 2f,
            strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round,
        ).build()
    }

    val Home by icon("M3 11l9-8 9 8M5 9.5V21h14V9.5M10 21v-6h4v6")
    val Check by icon("M10 21H5V3h9l5 5v3M14 3v5h5M8.5 9h2M8.5 13h2M16 20a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM18.6 18.9L22 22")
    val Ask by icon("M4 4h16v13H11l-5 4v-4H4zM9.8 8.6a2.3 2.3 0 1 1 3.3 2.1c-.8.4-1.1.8-1.1 1.4M12 14.4v.01")
    val Scales by icon("M12 4v16M8 20h8M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z")
    val Help by icon("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM5.7 5.7l3.8 3.8M14.5 14.5l3.8 3.8M18.3 5.7l-3.8 3.8M9.5 14.5l-3.8 3.8")
    val Mic by icon("M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3")
    val Stop by icon("M6 6h12v12H6z")
    val Play by icon("M7 4l13 8-13 8z")
    val Camera by icon("M4 7h4l2-3h4l2 3h4v13H4zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z")
    val Photo by icon("M3 4h18v16H3zM3 16l5-5 5 5 3-3 5 5M15.5 9v.01")
    val File by icon("M14 3H6v18h12V7zM14 3v4h4M9 12h6M9 16h6")
    val Phone by icon("M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z")
    val Link by icon("M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7")
    val Copy by icon("M9 9h11v12H9zM5 15H4V3h11v2")
    val Share by icon("M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.6 13.5l6.8 4M15.4 6.5l-6.8 4")
    val Print by icon("M6 9V3h12v6M6 18H3V9h18v9h-3M6 14h12v7H6z")
    val Trash by icon("M3 6h18M8 6V3h8v3M6 6l1 15h10l1-15")
    val Back by icon("M15 5l-7 7 7 7")
    val Next by icon("M9 5l7 7-7 7")
    val Down by icon("M5 9l7 7 7-7")
    val Critical by icon("M8 3h8l5 5v8l-5 5H8l-5-5V8zM9 9l6 6M15 9l-6 6")
    val Warning by icon("M12 3L2 20h20zM12 10v4M12 17v.01")
    val Info by icon("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8v.01")
    val Speaker by icon("M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11")
    val History by icon("M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2")
    val Shield by icon("M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z")
    val Money by icon("M3 6h18v12H3zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z")
    val Chat by icon("M4 4h16v13H11l-5 4v-4H4zM8 9h8M8 12.5h5")
    val Close by icon("M6 6l12 12M18 6L6 18")
    val Refresh by icon("M20 12a8 8 0 1 1-2.5-5.8L20 8M20 3v5h-5")
    val Write by icon("M4 20l1-5L16 4l4 4L9 19z")
}
