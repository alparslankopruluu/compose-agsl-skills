package dev.alparslan.composeagsl.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.DrawScope
import kotlin.math.sin

/** Opaque, procedurally drawn landscape, so layer effects have real detail to sample. */
@Composable
internal fun Landscape(night: Boolean, modifier: Modifier = Modifier) {
    Canvas(modifier.fillMaxSize()) {
        val sky = if (night) {
            listOf(Color(0xFF0B1030), Color(0xFF2B2F6B), Color(0xFF7A4E8F))
        } else {
            listOf(Color(0xFF2E7F9E), Color(0xFFF3A397), Color(0xFFF8EE94))
        }
        drawRect(Brush.verticalGradient(sky))
        if (night) {
            repeat(70) { i ->
                // The R2 sequence spreads points evenly without visible rows.
                val x = (i * 0.7548777f) % 1f
                val y = (i * 0.5698403f) % 1f * 0.62f
                drawCircle(
                    Color.White.copy(alpha = 0.35f + 0.6f * ((i * 7) % 10) / 10f),
                    radius = size.height * (0.003f + 0.004f * (i % 3)),
                    center = Offset(size.width * x, size.height * y),
                )
            }
        }
        val disc = Offset(size.width * 0.72f, size.height * if (night) 0.27f else 0.42f)
        val glow = if (night) Color(0xFFE9ECFF) else Color(0xFFFFF6CF)
        drawCircle(
            Brush.radialGradient(listOf(glow.copy(alpha = 0.55f), Color.Transparent), disc, size.height * 0.42f),
            radius = size.height * 0.42f,
            center = disc,
        )
        drawCircle(glow, radius = size.height * 0.12f, center = disc)

        val hills = if (night) {
            listOf(Color(0xFF3B2F66), Color(0xFF231F4A), Color(0xFF11122B))
        } else {
            listOf(Color(0xFFB8667A), Color(0xFF6B4A73), Color(0xFF2B2E4F))
        }
        hills.forEachIndexed { layer, color -> ridge(layer, color) }
    }
}

private fun DrawScope.ridge(layer: Int, color: Color) {
    val base = size.height * (0.60f + 0.13f * layer)
    val path = Path().apply {
        moveTo(0f, size.height)
        val steps = 80
        for (i in 0..steps) {
            val u = i / steps.toFloat()
            val height = sin(u * (7f + layer * 3f) + layer * 2.1f) * 0.07f +
                sin(u * (19f + layer * 5f) + layer) * 0.025f
            lineTo(size.width * u, base - size.height * height)
        }
        lineTo(size.width, size.height)
        close()
    }
    drawPath(path, color)
}
