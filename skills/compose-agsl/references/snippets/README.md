# AGSL snippets

These shaders are the reference implementations for the Compose AGSL skill. Each file lists the uniforms the host must set.

| Snippet | Host | Fallback below API 33 |
|---|---|---|
| [gradient.agsl](gradient.agsl) | `ShaderBrush` | `Brush.linearGradient` |
| [noise.agsl](noise.agsl) | `ShaderBrush` with a time uniform | static gradient using the same tint |
| [ripple.agsl](ripple.agsl) | `RenderEffect.createRuntimeShaderEffect` | expanding circle drawn over the content |

Run the checker before pasting a snippet into an app:

```bash
python3 skills/compose-agsl/scripts/agsl_check.py skills/compose-agsl/references/snippets
```
