# AGSL language notes

Primary sources: [AGSL overview](https://developer.android.com/develop/ui/views/graphics/agsl), [AGSL vs GLSL](https://developer.android.com/develop/ui/views/graphics/agsl/agsl-vs-glsl), [quick reference](https://developer.android.com/develop/ui/views/graphics/agsl/agsl-quick-reference).

AGSL is fixed at the GLSL ES 1.0 feature set, with Android-specific types and hosts.

## Entry point and coordinates

```agsl
half4 main(float2 fragCoord) {
    return half4(1.0, 0.0, 0.0, 1.0);
}
```

`main` must return `half4`, `float4`, or `vec4`. Three-component returns do not compile.

`fragCoord` is in the local Canvas or RenderNode space, origin top-left. GLSL `gl_FragCoord` is usually bottom-left. To flip a port, pass `resolution` and use `resolution.y - fragCoord.y`, or set a local matrix on the shader.

## Types and precision

- `float` / `float2` / `vec2` are highp.
- `half` / `half4` are mediump. Prefer `half` for color.
- Prefer an explicit constructor when mixing `half` and `float`: `half(t)`, `float(h)`, `half4(color)`. The API 35 compiler also converts implicitly, including a `float4` returned from `half4 main`, so the checker reports this as a warning.
- Integer literals convert to float in constructors. Do not assume every GLSL implicit conversion exists.

The official docs allow `return half4(scaled, 0, 1);` when `scaled` is `float2`.

## Uniforms

```agsl
uniform float2 resolution;
uniform float time;
layout(color) uniform half4 tint;
uniform shader content;
```

| AGSL | Kotlin |
|---|---|
| `float` / `float2` / `float3` / `float4` | `setFloatUniform` |
| `int` vectors | `setIntUniform` |
| `layout(color)` `half4`/`float4` | `setColorUniform` |
| `shader` | `setInputShader` or `RenderEffect.createRuntimeShaderEffect` |
| raw bitmap data | `setInputBuffer` |

Unset float uniforms default to 0. Unset color and shader uniforms are undefined.

## Sampling

There is no `sampler2D`. Bind any Android `Shader`, including `BitmapShader` and another `RuntimeShader`:

```agsl
uniform shader image;
half4 main(float2 fragCoord) {
    return image.eval(fragCoord);
}
```

`eval` uses pixel coordinates. Bitmap shaders are not 0–1 UV textures.

## Language limits that catch GLSL ports

- No `#version`, `#define`, `#ifdef`, `#include`
- No `attribute`, `varying`, `invariant`
- No `discard`
- No recursion
- `for` loops must unroll
- Structs only at global scope
- Arrays are 1-D, fixed size, and cannot be returned or assigned

## Color

The working space is the destination color space. Use `toLinearSrgb` / `fromLinearSrgb` when the math needs linear light. Returned colors are premultiplied: `[r*a, g*a, b*a, a]`.
