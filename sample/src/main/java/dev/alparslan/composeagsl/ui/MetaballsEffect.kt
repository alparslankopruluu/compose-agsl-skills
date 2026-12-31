package dev.alparslan.composeagsl.ui

import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.isSpecified
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ShaderBrush
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import dev.alparslan.composeagsl.ShaderAssets
import kotlin.math.cos
import kotlin.math.sin

private val LiquidStart = Color(0xFFFF6F91)
private val LiquidEnd = Color(0xFFFFC75F)

@Composable
internal fun MetaballsEffect(agslAvailable: Boolean) {
    val assets = LocalContext.current.assets
    val source = remember { ShaderAssets.read(assets, "metaballs.agsl") }
    var blobSize by rememberSaveable { mutableFloatStateOf(30f) }
    var merge by rememberSaveable { mutableFloatStateOf(48f) }
    var touch by remember { mutableStateOf(Offset.Unspecified) }
    val seconds = rememberFrameSeconds(running = true)

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(240.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(Color(0xFF1B1430))
            .pointerInput(Unit) {
                // Horizontal start only, so a vertical swipe still scrolls the page.
                detectHorizontalDragGestures(onDragStart = { touch = it }) { change, _ ->
                    change.consume()
                    touch = change.position
                }
            }
            .then(
                if (agslAvailable && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    Modifier.metaballs(
                        source = source,
                        seconds = { seconds.value },
                        touch = { touch },
                        blobSizeDp = { blobSize },
                        mergeDp = { merge },
                    )
                } else {
                    Modifier.drawBehind {
                        val center = if (touch.isSpecified) touch else Offset(size.width / 2f, size.height / 2f)
                        drawCircle(LiquidStart, blobSize.dp.toPx() * 1.15f, center)
                        repeat(6) { i ->
                            val t = seconds.value
                            drawCircle(
                                lerp(LiquidStart, LiquidEnd, i / 5f),
                                radius = blobSize.dp.toPx() * (0.90f + 0.20f * sin(i * 2.1f)),
                                center = Offset(
                                    size.width * (0.5f + 0.38f * sin(t * (0.50f + i * 0.09f) + i * 1.7f)),
                                    size.height * (0.5f + 0.30f * cos(t * (0.41f + i * 0.11f) + i * 2.3f)),
                                ),
                            )
                        }
                    }
                },
            ),
    )
    UniformSlider("blobSize", blobSize, 12f..56f) { blobSize = it }
    UniformSlider("merge", merge, 1f..120f) { merge = it }
}

@RequiresApi(Build.VERSION_CODES.TIRAMISU)
private fun Modifier.metaballs(
    source: String,
    seconds: () -> Float,
    touch: () -> Offset,
    blobSizeDp: () -> Float,
    mergeDp: () -> Float,
): Modifier = drawWithCache {
    val shader = RuntimeShader(source)
    val brush = ShaderBrush(shader)
    shader.setFloatUniform("resolution", size.width, size.height)
    shader.setColorUniform("startColor", LiquidStart.toArgb())
    shader.setColorUniform("endColor", LiquidEnd.toArgb())
    onDrawBehind {
        val finger = touch().let { if (it.isSpecified) it else Offset(size.width / 2f, size.height / 2f) }
        shader.setFloatUniform("time", seconds())
        shader.setFloatUniform("touch", finger.x, finger.y)
        shader.setFloatUniform("blobSize", blobSizeDp().dp.toPx())
        shader.setFloatUniform("merge", mergeDp().dp.toPx())
        drawRect(brush)
    }
}
