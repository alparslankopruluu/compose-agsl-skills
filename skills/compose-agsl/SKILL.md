---
name: compose-agsl
description: >-
  Write, debug, and optimize AGSL RuntimeShader effects for Jetpack Compose.
  Use for Android Graphics Shading Language, ShaderBrush, RenderEffect,
  half/float precision, API 33 guards, and GLSL-to-AGSL ports. Includes a
  snippet library, a static checker, and an on-device compile and render command. Excludes GLSL-only Shadertoy work,
  HLSL, and View-system XML layouts unless the user asks to host AGSL there.
license: MIT
---

# Compose AGSL

Write shaders for Android's Canvas pipeline, then host them in Compose. AGSL looks like GLSL and fails like a different language: `main` returns a color, Y grows downward, textures are `shader.eval`, and `RuntimeShader` exists only on API 33+.

Read [references/agsl-language.md](references/agsl-language.md) before porting GLSL. Read [references/compose-integration.md](references/compose-integration.md) before touching Kotlin.

## Workflow

1. **Pick the host.** Use `ShaderBrush` when the shader paints pixels (gradient, noise, pattern). Use `RenderEffect.createRuntimeShaderEffect` when the shader must sample existing Compose content (ripple, distortion, color grade). Do not use a `RenderEffect` for a full-screen fill that a brush can draw.
2. **Start from a snippet.** Open [references/snippets](references/snippets/README.md) and copy the closest shader. Keep the uniform names unless the user already has a host contract.
3. **Write AGSL, not GLSL.** `half4 main(float2 fragCoord)`, no `#version`, no `gl_FragColor`, no `sampler2D`. Origin is the top-left of the draw or layer. Return premultiplied alpha.
4. **Validate.** From the repository root:

   ```bash
   python3 skills/compose-agsl/scripts/agsl_check.py path/to/effect.agsl --kotlin path/to/Host.kt
   ```

   Fix every error. Treat `color-uniform-layout` warnings as required unless the uniform is not a color. The checker is not a compiler, so a clean lint is not proof.
5. **Compile and look.** With an API 33+ device or emulator online and the sample's debug build installed (`./gradlew :sample:installDebug`), run the shader through the real compiler:

   ```bash
   python3 skills/compose-agsl/scripts/agsl_run.py path/to/effect.agsl --time 0,0.5,1 --uniform blur=24 --color tint=#7FDBDA --out agsl-out
   ```

   It prints compiler errors with line numbers, or writes one PNG per time. Open the PNG and judge it. Fix, then rerun until the image is right. `resolution`/`iResolution`, `time`/`iTime`, and `uniform shader` inputs are filled in for you; set every other uniform it lists as a default. `every pixel is ...` means the effect is probably broken. Exit code 1 is a shader problem, 2 is a setup problem.
6. **Integrate in Compose.** Create the `RuntimeShader` once (`remember` or `drawWithCache`). Set size uniforms from the draw or layer size. Guard every `RuntimeShader` / `createRuntimeShaderEffect` call with `Build.VERSION.SDK_INT >= 33` and keep a Compose fallback that still communicates the same UI state.
7. **Check performance.** Prefer `half` for color, `float` for coordinates. Keep loops compile-time bounded. Do not `eval` a child shader in a large loop unless the user accepts the cost. Recreate the shader only when the source string changes, not every frame.

## Hard rules

- `RuntimeShader` and runtime `RenderEffect` shaders require API 33. `RenderEffect` blur on API 31–32 is not a substitute for AGSL.
- Color uniforms that represent colors use `layout(color) uniform half4 name;` and `setColorUniform`.
- Shader inputs use `uniform shader name;` and `name.eval(pixelCoord)`. Sample coordinates are pixels, not 0–1 UVs.
- AGSL has no preprocessor. Use `const float` instead of `#define`.
- `discard` is illegal. Write alpha 0 instead.
- Declarations need braces: `if (c) { int y = 0; }`.
- `for` loops must be unrollable: constant start, end, and increment.

## Debugging

When the image is wrong, inspect one field at a time by returning it as color:

- UV / `fragCoord`: `half4(half2(uv), 0.0, 1.0)`
- a mask: `half4(half3(mask), 1.0)`
- a sampled child: `content.eval(fragCoord)`

Common failures:

| Symptom | Likely cause |
|---|---|
| `RuntimeShader` constructor throws | GLSL syntax, type mismatch, missing `main` |
| Effect is black or missing | uniform not set, fully transparent layer, `RenderEffect` without a background |
| Colors look washed out or too dark | missing `layout(color)`, or straight alpha written as premultiplied |
| Effect mirrored vertically versus a Shadertoy port | GLSL Y is bottom-up; AGSL Y is top-down |
| Crash on older devices | missing API 33 guard |
| Process aborts in native code | a `set*Uniform` name that the shader does not declare; run the checker with `--kotlin` |

## Snippet routing

| Need | File |
|---|---|
| Two-stop fill | `references/snippets/gradient.agsl` |
| Animated procedural fill | `references/snippets/noise.agsl` |
| Tap distortion of existing UI | `references/snippets/ripple.agsl` |
| Liquid blobs that merge | `references/snippets/metaballs.agsl` |
| Blurred, refracting panel over UI | `references/snippets/frosted_glass.agsl` |
| Noise dissolve between two screens | `references/snippets/dissolve.agsl` |

## Delivery

Return the AGSL source, the Compose host, the API 33 fallback, the checker command you ran, and the `agsl_run.py` result. Name every uniform and the Kotlin setter that writes it. If you could not compile on a device, say so.
