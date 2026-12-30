# compose-agsl-skills

An agent skill that teaches coding agents to write, debug, and optimize [AGSL](https://developer.android.com/develop/ui/views/graphics/agsl) `RuntimeShader` effects for Jetpack Compose.

Plain AGSL sample libraries already exist. This repository adds the missing loop around them: a skill workflow, a static checker for common GLSL-port mistakes, and a small Compose sample that runs the same shaders with an API &lt; 33 fallback.

## What this is

- [`skills/compose-agsl`](skills/compose-agsl/SKILL.md): the installable skill. It covers host choice (`ShaderBrush` vs `RenderEffect`), AGSL rules, Compose integration, API 33 guards, and performance notes.
- [`skills/compose-agsl/scripts/agsl_check.py`](skills/compose-agsl/scripts/agsl_check.py): a stdlib Python checker for GLSL-only syntax, missing uniforms, unused uniforms, color uniforms without `layout(color)`, and `half`/`float` mismatches. Optional `--kotlin` compares shader uniforms with `set*Uniform` calls.
- [`skills/compose-agsl/references/snippets`](skills/compose-agsl/references/snippets): three documented shaders — gradient, noise, and ripple.
- [`sample/`](sample): a minimal Compose app that loads those snippets. On API 33+ it runs `RuntimeShader`. Below API 33 it draws a built-in Compose fallback.

The checker is not a compiler. A clean lint still needs a run on an API 33+ device or emulator.

## Install

Clone the repository, then copy the skill into the agent directory you use:

```bash
git clone https://github.com/alparslankopruluu/compose-agsl-skills.git
cd compose-agsl-skills
```

- Claude Code: copy `skills/compose-agsl` to `~/.claude/skills/`
- Cursor: copy `skills/compose-agsl` to `~/.cursor/skills/`
- Codex: copy `skills/compose-agsl` to `~/.agents/skills/`
- Gemini CLI: point the agent at `skills/compose-agsl/SKILL.md`

If you use the [skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add alparslankopruluu/compose-agsl-skills
```

## Use

Ask the agent in the host project:

> Use the compose-agsl skill. Add a Compose header background that slowly shifts with value noise. Guard RuntimeShader with API 33 and keep a static gradient fallback.

> This Shadertoy port crashes in RuntimeShader. Check it with the AGSL checker, fix GLSL leftovers, and wire the uniforms in Kotlin.

> Apply a tap ripple to this card with RenderEffect on API 33+. Below that, draw an expanding circle.

Validate a shader yourself:

```bash
python3 skills/compose-agsl/scripts/agsl_check.py skills/compose-agsl/references/snippets
python3 tests/test_agsl_check.py
python3 tests/test_sample_shaders.py
```

Run the sample (API 33+ device or emulator for the shaders; older APIs show fallbacks):

```bash
./gradlew :sample:installDebug
```

## Architecture

```text
skills/compose-agsl/          installed skill
  SKILL.md                    workflow, hard rules, debugging
  references/                 language notes, Compose hosting, snippets
  scripts/agsl_check.py       static checker
sample/                       Compose host for the three snippets
tests/                        checker unit tests
```

The sample ships copies of the skill snippets under `sample/src/main/assets/shaders`. CI fails if those copies drift.

## Roadmap

- Compile shaders on device in CI with an instrumentation test
- More snippets: SDF shapes, color grade, bitmap displacement
- A `--strict` host check that also reads Java sources
- Adapter notes for agents that cannot load skill folders

## License

[MIT](LICENSE)
