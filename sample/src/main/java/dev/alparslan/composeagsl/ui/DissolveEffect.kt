package dev.alparslan.composeagsl.ui

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import dev.alparslan.composeagsl.ShaderAssets
import kotlinx.coroutines.launch

private val Ember = Color(0xFFFFB05C)

@Composable
internal fun DissolveEffect(agslAvailable: Boolean) {
    val assets = LocalContext.current.assets
    val source = remember { ShaderAssets.read(assets, "dissolve.agsl") }
    val progress = remember { Animatable(0f) }
    var edge by rememberSaveable { mutableFloatStateOf(0.16f) }
    var distortion by rememberSaveable { mutableFloatStateOf(16f) }
    val scope = rememberCoroutineScope()
    val shader = remember(agslAvailable, source) {
        if (agslAvailable && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) RuntimeShader(source) else null
    }

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(240.dp)
            .clip(RoundedCornerShape(16.dp))
            .pointerInput(Unit) {
                detectTapGestures {
                    scope.launch {
                        val target = if (progress.targetValue < 0.5f) 1f else 0f
                        progress.animateTo(target, tween(1800, easing = LinearOutSlowInEasing))
                    }
                }
            },
    ) {
        Landscape(night = true)
        Box(
            modifier = Modifier
                .fillMaxSize()
                .graphicsLayer {
                    if (shader != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        shader.setFloatUniform("resolution", size.width, size.height)
                        shader.setFloatUniform("progress", progress.value)
                        shader.setFloatUniform("edge", edge)
                        shader.setFloatUniform("distortion", distortion.dp.toPx())
                        shader.setColorUniform("glow", Ember.toArgb())
                        renderEffect = RenderEffect
                            .createRuntimeShaderEffect(shader, "content")
                            .asComposeRenderEffect()
                    } else {
                        alpha = 1f - progress.value
                    }
                },
        ) {
            Landscape(night = false)
        }
    }
    UniformSlider("progress", progress.value, 0f..1f) { scope.launch { progress.snapTo(it) } }
    UniformSlider("edge", edge, 0.02f..0.4f) { edge = it }
    UniformSlider("distortion", distortion, 0f..48f) { distortion = it }
}
