package dev.alparslan.composeagsl.ui

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.drag
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import dev.alparslan.composeagsl.ShaderAssets
import kotlin.math.abs

private val GlassTint = Color(0x24FFFFFF)
private val HalfWidth = 84.dp
private val HalfHeight = 56.dp
private val Corner = 28.dp

@Composable
internal fun FrostedGlassEffect(agslAvailable: Boolean) {
    val assets = LocalContext.current.assets
    val source = remember { ShaderAssets.read(assets, "frosted_glass.agsl") }
    var blur by rememberSaveable { mutableFloatStateOf(12f) }
    var refraction by rememberSaveable { mutableFloatStateOf(22f) }
    // Panel centre as a fraction of the box, so it survives a resize.
    var position by remember { mutableStateOf(Offset(0.5f, 0.5f)) }
    val shader = remember(agslAvailable, source) {
        if (agslAvailable && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) RuntimeShader(source) else null
    }

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(240.dp)
            .clip(RoundedCornerShape(16.dp))
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val fromCenter = down.position - Offset(position.x * size.width, position.y * size.height)
                    // Outside the panel, leave the gesture to the scrolling list.
                    val onPanel = abs(fromCenter.x) <= HalfWidth.toPx() && abs(fromCenter.y) <= HalfHeight.toPx()
                    if (onPanel) {
                        drag(down.id) { change ->
                            val move = change.positionChange()
                            change.consume()
                            position = Offset(
                                (position.x + move.x / size.width).coerceIn(0f, 1f),
                                (position.y + move.y / size.height).coerceIn(0f, 1f),
                            )
                        }
                    }
                }
            }
            .then(
                if (shader != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    Modifier.graphicsLayer {
                        shader.setFloatUniform("resolution", size.width, size.height)
                        shader.setFloatUniform("center", position.x * size.width, position.y * size.height)
                        shader.setFloatUniform("halfSize", HalfWidth.toPx(), HalfHeight.toPx())
                        shader.setFloatUniform("cornerRadius", Corner.toPx())
                        shader.setFloatUniform("blur", blur.dp.toPx())
                        shader.setFloatUniform("refraction", refraction.dp.toPx())
                        shader.setColorUniform("tint", GlassTint.toArgb())
                        renderEffect = RenderEffect
                            .createRuntimeShaderEffect(shader, "content")
                            .asComposeRenderEffect()
                    }
                } else {
                    Modifier.drawWithContent {
                        drawContent()
                        val half = Size(HalfWidth.toPx(), HalfHeight.toPx())
                        drawRoundRect(
                            Color.White.copy(alpha = 0.55f),
                            topLeft = Offset(position.x * size.width - half.width, position.y * size.height - half.height),
                            size = half * 2f,
                            cornerRadius = CornerRadius(Corner.toPx()),
                        )
                    }
                },
            ),
        contentAlignment = Alignment.Center,
    ) {
        Landscape(night = false, modifier = Modifier.fillMaxSize())
        Text(
            "Drag the glass",
            color = Color.White,
            fontWeight = FontWeight.Bold,
            style = MaterialTheme.typography.headlineLarge,
        )
    }
    UniformSlider("blur", blur, 0f..32f) { blur = it }
    UniformSlider("refraction", refraction, 0f..60f) { refraction = it }
}
