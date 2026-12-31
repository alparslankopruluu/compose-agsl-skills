#!/usr/bin/env python3
"""Tests for the AGSL checker. Stdlib unittest only."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "skills" / "compose-agsl" / "scripts" / "agsl_check.py"
SNIPPETS = ROOT / "skills" / "compose-agsl" / "references" / "snippets"


def run_checker(*args: str, source: str | None = None, suffix: str = ".agsl") -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(CHECKER), *args]
    tmp_path: Path | None = None
    if source is not None:
        handle = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
        handle.write(source)
        handle.close()
        tmp_path = Path(handle.name)
        command.append(str(tmp_path))
    try:
        return subprocess.run(command, check=False, capture_output=True, text=True)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def findings(result: subprocess.CompletedProcess[str]) -> list[dict[str, object]]:
    payload = json.loads(result.stdout)
    return list(payload["findings"])


def codes(result: subprocess.CompletedProcess[str]) -> set[str]:
    return {str(item["code"]) for item in findings(result)}


VALID_GRADIENT = """
uniform float2 resolution;
layout(color) uniform half4 startColor;
layout(color) uniform half4 endColor;

half4 main(float2 fragCoord) {
    float2 uv = fragCoord / resolution;
    float t = saturate(uv.x);
    return mix(startColor, endColor, half(t));
}
"""


class AgslCheckerTests(unittest.TestCase):
    def test_valid_shader_has_no_errors(self) -> None:
        result = run_checker("--json", source=VALID_GRADIENT)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(findings(result), [])

    def test_official_half4_constructor_from_float2_is_allowed(self) -> None:
        source = """
        uniform float2 iResolution;
        half4 main(float2 fragCoord) {
            float2 scaled = fragCoord / iResolution.xy;
            return half4(scaled, 0, 1);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("half-float", codes(result))

    def test_detects_glsl_frag_color_and_void_main(self) -> None:
        source = """
        void main() {
            gl_FragColor = vec4(1.0, 0.0, 0.0, 1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertTrue({"glsl-void-main", "glsl-frag-color"} <= codes(result))

    def test_detects_glsl_frag_coord_builtin(self) -> None:
        source = """
        half4 main(float2 fragCoord) {
            float2 uv = gl_FragCoord.xy;
            return half4(uv, 0.0, 1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("glsl-frag-coord", codes(result))

    def test_detects_sampler_and_texture_calls(self) -> None:
        source = """
        uniform sampler2D tex;
        half4 main(float2 fragCoord) {
            return texture2D(tex, fragCoord);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertTrue({"glsl-sampler", "glsl-texture"} <= codes(result))

    def test_detects_preprocessor_and_precision(self) -> None:
        source = """
        #version 300 es
        precision mediump float;
        #define PI 3.14
        half4 main(float2 fragCoord) {
            return half4(1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertTrue({"glsl-preprocessor", "glsl-precision"} <= codes(result))

    def test_detects_discard_and_varying(self) -> None:
        source = """
        varying float2 vUv;
        half4 main(float2 fragCoord) {
            discard;
            return half4(1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertTrue({"glsl-varying", "agsl-discard"} <= codes(result))

    def test_missing_main_is_an_error(self) -> None:
        source = """
        half4 shade(float2 fragCoord) {
            return half4(1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing-main", codes(result))

    def test_used_identifier_without_uniform_declaration(self) -> None:
        source = """
        half4 main(float2 fragCoord) {
            float2 uv = fragCoord / resolution;
            return half4(uv, 0.0, 1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing-uniform", codes(result))

    def test_unused_uniform_is_a_warning(self) -> None:
        source = """
        uniform float time;
        half4 main(float2 fragCoord) {
            return half4(1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("unused-uniform", codes(result))

    def test_color_uniform_without_layout_is_a_warning(self) -> None:
        source = """
        uniform half4 tint;
        half4 main(float2 fragCoord) {
            return tint;
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("color-uniform-layout", codes(result))

    def test_half_main_returning_float4_is_a_warning(self) -> None:
        source = """
        half4 main(float2 fragCoord) {
            return float4(1.0, 0.0, 0.0, 1.0);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 0)
        self.assertIn("half-float", codes(result))
        # RuntimeShader accepts the implicit conversion, so this must not fail the run.
        self.assertEqual({item["severity"] for item in findings(result)}, {"warning"})

    def test_assigning_float_to_half_without_cast_is_a_warning(self) -> None:
        source = """
        half4 main(float2 fragCoord) {
            float t = 0.5;
            half h = t;
            return half4(h);
        }
        """
        result = run_checker("--json", source=source)
        self.assertEqual(result.returncode, 0)
        self.assertIn("half-float", codes(result))
        # RuntimeShader accepts the implicit conversion, so this must not fail the run.
        self.assertEqual({item["severity"] for item in findings(result)}, {"warning"})

    def test_kotlin_setters_must_match_declared_uniforms(self) -> None:
        shader = """
        uniform float2 resolution;
        uniform float time;
        half4 main(float2 fragCoord) {
            float2 uv = fragCoord / resolution;
            return half4(uv, fract(time), 1.0);
        }
        """
        kotlin = """
        shader.setFloatUniform("resolution", size.width, size.height)
        shader.setFloatUniform("iTime", time)
        """
        with tempfile.TemporaryDirectory() as tmp:
            shader_path = Path(tmp) / "effect.agsl"
            kotlin_path = Path(tmp) / "Effect.kt"
            shader_path.write_text(shader, encoding="utf-8")
            kotlin_path.write_text(kotlin, encoding="utf-8")
            result = run_checker("--json", "--kotlin", str(kotlin_path), str(shader_path))
        self.assertEqual(result.returncode, 1)
        self.assertIn("kotlin-uniform-mismatch", codes(result))

    def test_bundled_snippets_pass(self) -> None:
        result = run_checker("--json", str(SNIPPETS))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        error_findings = [item for item in findings(result) if item["severity"] == "error"]
        self.assertEqual(error_findings, [])

    def test_human_output_includes_file_and_code(self) -> None:
        result = run_checker(source="void main() { gl_FragColor = vec4(1.0); }")
        self.assertEqual(result.returncode, 1)
        self.assertIn("glsl-void-main", result.stdout)
        self.assertIn("glsl-frag-color", result.stdout)

    def test_three_component_main_is_an_error(self) -> None:
        result = run_checker("--json", source="half3 main(float2 fragCoord) { return half3(1.0); }")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing-main", codes(result))


if __name__ == "__main__":
    unittest.main()
