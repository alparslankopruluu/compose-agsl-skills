package dev.alparslan.composeagsl.ui

import android.graphics.RuntimeShader
import android.os.Build
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ShaderBrush
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import dev.alparslan.composeagsl.AgslSupport
import dev.alparslan.composeagsl.ShaderAssets

private val Ink = Color(0xFF0E141B)
private val Panel = Color(0xFF18222C)
private val Start = Color(0xFFF3A397)
private val End = Color(0xFFF8EE94)
internal val Tint = Color(0xFF7FDBDA)
internal val Muted = Color(0xFFB7C3CE)

@Composable
fun SampleApp() {
    MaterialTheme(colorScheme = darkColorScheme(background = Ink, surface = Panel)) {
        val agsl = AgslSupport.isRuntimeShaderAvailable()
        Scaffold(containerColor = Ink) { padding ->
            LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
                contentPadding = PaddingValues(20.dp),
                verticalArrangement = Arrangement.spacedBy(20.dp),
            ) {
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Compose AGSL", style = MaterialTheme.typography.headlineMedium, color = Color.White)
                        Text(
                            text = if (agsl) {
                                "RuntimeShader is available on this device (API ${Build.VERSION.SDK_INT})."
                            } else {
                                "API ${Build.VERSION.SDK_INT} is below 33, so each card uses its Compose fallback."
                            },
                            color = Muted,
                        )
                    }
                }
                item {
                    EffectCard(title = "Metaballs", subtitle = "ShaderBrush · metaballs.agsl · drag inside") {
                        MetaballsEffect(agslAvailable = agsl)
                    }
                }
                item {
                    EffectCard(title = "Frosted glass", subtitle = "RenderEffect · frosted_glass.agsl · drag the panel") {
                        FrostedGlassEffect(agslAvailable = agsl)
                    }
                }
                item {
                    EffectCard(title = "Dissolve", subtitle = "RenderEffect · dissolve.agsl · tap to switch") {
                        DissolveEffect(agslAvailable = agsl)
                    }
                }
                item {
                    EffectCard(title = "Ripple", subtitle = "RenderEffect · ripple.agsl · tap the panel") {
                        RippleEffect(agslAvailable = agsl)
                    }
                }
                item {
                    EffectCard(title = "Noise", subtitle = "ShaderBrush · noise.agsl") {
                        NoiseEffect(agslAvailable = agsl)
                    }
                }
                item {
                    EffectCard(title = "Gradient", subtitle = "ShaderBrush · gradient.agsl") {
                        GradientEffect(agslAvailable = agsl)
                    }
                }
            }
        }
    }
}

@Composable
private fun EffectCard(
    title: String,
    subtitle: String,
    content: @Composable () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(Panel)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(title, style = MaterialTheme.typography.titleMedium, color = Color.White)
        Text(subtitle, style = MaterialTheme.typography.bodySmall, color = Muted)
        content()
    }
}

@Composable
private fun GradientEffect(agslAvailable: Boolean) {
    val assets = LocalContext.current.assets
    val shaderSource = remember { ShaderAssets.read(assets, "gradient.agsl") }
    val fallback = Brush.linearGradient(listOf(Start, End))
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(140.dp)
            .clip(RoundedCornerShape(16.dp))
            .then(
                if (agslAvailable) {
                    Modifier.agslGradient(shaderSource)
                } else {
                    Modifier.background(fallback)
                },
            ),
    )
}

private fun Modifier.agslGradient(shaderSource: String): Modifier {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
        return background(Brush.linearGradient(listOf(Start, End)))
    }
    return drawWithCache {
        val shader = RuntimeShader(shaderSource)
        val brush = ShaderBrush(shader)
        shader.setFloatUniform("resolution", size.width, size.height)
        shader.setColorUniform("startColor", Start.toArgb())
        shader.setColorUniform("endColor", End.toArgb())
        onDrawBehind {
            drawRect(brush)
        }
    }
}

@Composable
private fun NoiseEffect(agslAvailable: Boolean) {
    val assets = LocalContext.current.assets
    val shaderSource = remember { ShaderAssets.read(assets, "noise.agsl") }
    val seconds = rememberFrameSeconds(running = agslAvailable)
    val fallback = Brush.verticalGradient(listOf(Tint.copy(alpha = 0.35f), Tint))
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(140.dp)
            .clip(RoundedCornerShape(16.dp))
            .then(
                if (agslAvailable) {
                    Modifier.agslNoise(shaderSource) { seconds.value }
                } else {
                    Modifier.background(fallback)
                },
            ),
    )
}

private fun Modifier.agslNoise(shaderSource: String, seconds: () -> Float): Modifier {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
        return background(Brush.verticalGradient(listOf(Tint.copy(alpha = 0.35f), Tint)))
    }
    return drawWithCache {
        val shader = RuntimeShader(shaderSource)
        val brush = ShaderBrush(shader)
        shader.setFloatUniform("resolution", size.width, size.height)
        shader.setColorUniform("tint", Tint.toArgb())
        onDrawBehind {
            shader.setFloatUniform("time", seconds())
            drawRect(brush)
        }
    }
}

@Composable
private fun RippleEffect(agslAvailable: Boolean) {
    val assets = LocalContext.current.assets
    val shaderSource = remember { ShaderAssets.read(assets, "ripple.agsl") }
    var tap by remember { mutableStateOf(Offset.Unspecified) }
    var amplitude by rememberSaveable { mutableFloatStateOf(18f) }
    var timeSeconds by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(tap) {
        if (tap == Offset.Unspecified) return@LaunchedEffect
        val start = withFrameNanos { it }
        while (true) {
            val now = withFrameNanos { it }
            timeSeconds = (now - start) / 1_000_000_000f
            if (timeSeconds > 1.2f) break
        }
    }

    val shader = remember(agslAvailable, shaderSource) {
        if (agslAvailable && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            RuntimeShader(shaderSource)
        } else {
            null
        }
    }

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(160.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(Color(0xFF223140))
            .pointerInput(Unit) {
                detectTapGestures { offset ->
                    tap = offset
                    timeSeconds = 0f
                }
            }
            .then(
                if (shader != null && tap != Offset.Unspecified && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    Modifier.graphicsLayer {
                        shader.setFloatUniform("resolution", size.width, size.height)
                        shader.setFloatUniform("center", tap.x, tap.y)
                        shader.setFloatUniform("time", timeSeconds)
                        shader.setFloatUniform("amplitude", amplitude)
                        renderEffect = android.graphics.RenderEffect
                            .createRuntimeShaderEffect(shader, "content")
                            .asComposeRenderEffect()
                    }
                } else {
                    Modifier
                },
            )
            .drawWithContent {
                drawContent()
                if (!agslAvailable && tap != Offset.Unspecified) {
                    val radius = timeSeconds * 280f
                    drawCircle(
                        color = Color.White.copy(alpha = (1f - timeSeconds / 1.2f).coerceIn(0f, 1f) * 0.35f),
                        radius = radius,
                        center = tap,
                    )
                }
            }
            .padding(16.dp),
    ) {
        Column {
            Text("Tap to ripple", color = Color.White, style = MaterialTheme.typography.titleSmall)
            Spacer(Modifier.height(8.dp))
            Text(
                "The shader samples this panel. Below API 33 the fallback draws an expanding circle.",
                color = Muted,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
    UniformSlider("amplitude", amplitude, 0f..60f) { amplitude = it }
}
