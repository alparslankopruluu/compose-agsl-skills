# Compose integration

`RuntimeShader` is an `android.graphics.Shader` added in API 33. Compose can wrap it as a `ShaderBrush` or apply it as a `RenderEffect`.

## API guard

```kotlin
val agslAvailable = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
```

Keep a fallback that preserves layout and interaction. A static gradient, a Material color, or a drawn circle is enough. Do not call `RuntimeShader` on API 32.

Lint needs either this `SDK_INT` check or `@RequiresApi(Build.VERSION_CODES.TIRAMISU)` on the function that constructs the shader.

## ShaderBrush

Create the shader in `drawWithCache` so it is not rebuilt every frame. Update animated uniforms inside `onDrawBehind`.

```kotlin
Modifier.drawWithCache {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
        onDrawBehind { drawRect(fallbackBrush) }
    } else {
        val shader = RuntimeShader(GRADIENT_AGSL)
        val brush = ShaderBrush(shader)
        shader.setFloatUniform("resolution", size.width, size.height)
        onDrawBehind {
            shader.setColorUniform("startColor", startArgb)
            shader.setColorUniform("endColor", endArgb)
            drawRect(brush)
        }
    }
}
```

`ShaderBrush(shader)` is the direct wrapper. Override `createShader(size)` only when the shader must be rebuilt for a new size.

## RenderEffect

`RenderEffect.createRuntimeShaderEffect(shader, "content")` binds the layer contents to `uniform shader content`. Convert the platform effect with `asComposeRenderEffect()` before assigning it to `graphicsLayer { renderEffect = ... }`.

The host composable needs a non-transparent background or the layer can disappear. `RenderEffect` itself exists from API 31, but the runtime shader factory is API 33.

```kotlin
Modifier.graphicsLayer {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        renderEffect = RenderEffect
            .createRuntimeShaderEffect(shader, "content")
            .asComposeRenderEffect()
    }
}
```

## Uniform updates

Set size uniforms whenever the draw size is known. Drive `time` from `withFrameNanos`, `rememberInfiniteTransition`, or a gesture clock. Do not allocate a new `RuntimeShader` to change a uniform.

Match setter names to the AGSL declarations. Run:

```bash
python3 skills/compose-agsl/scripts/agsl_check.py effect.agsl --kotlin Host.kt
```

## Performance

- Cache the shader. Source compilation happens in the `RuntimeShader` constructor.
- Prefer one full-screen pass over several overlapping shader layers.
- Child `eval` calls are not free. A ripple that samples once per pixel is normal; `frosted_glass.agsl` samples 24 times inside its panel, so keep such panels small and do not stack them.
- Read animated state inside `onDrawBehind` or `graphicsLayer { }`, for example through a `() -> Float` parameter. Capturing the value in the `drawWithCache` block rebuilds the cache, and recompiles the shader, every frame.
- Animate with uniforms. Changing the shader string recompiles.
- Mediump/`half` is enough for most UI color. Keep coordinates and large distances in `float` so hashes and lengths do not lose precision.

## Sample

The `:sample` module in this repository shows every snippet with API &lt; 33 fallbacks, and drives their uniforms with live sliders. It is a host example, not a published library.
