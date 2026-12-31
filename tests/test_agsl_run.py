#!/usr/bin/env python3
"""Tests for the device runner, using a fake adb. Stdlib unittest only."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "compose-agsl" / "scripts"
RUNNER = SCRIPTS / "agsl_run.py"
sys.path.insert(0, str(SCRIPTS))
import agsl_run  # noqa: E402

FAKE_ADB = """#!{python}
import base64, os, sys
args = sys.argv[1:]
if args[:1] == ["-s"]:
    args = args[2:]
if args[0] == "devices":
    print("List of devices attached")
    print(os.environ["FAKE_DEVICES"].replace(";", "\\n"))
elif args[:2] == ["shell", "pm"]:
    print(os.environ.get("FAKE_PACKAGE", "package:/data/app/base.apk"))
elif args[:3] == ["shell", "am", "broadcast"]:
    open(os.environ["FAKE_REQUEST"], "w").write(base64.b64decode(args[-1]).decode())
    reply = base64.b64encode(os.environ["FAKE_REPLY"].encode()).decode()
    print('Broadcast completed: result=0, data="' + reply + '"')
elif args[0] == "exec-out":
    sys.stdout.buffer.write(b"\\x89PNG fake")
"""

SHADER = """uniform float2 resolution;
uniform float time;
layout(color) uniform half4 tint;
half4 main(float2 p) { return tint * half(p.x / resolution.x + time); }
"""


class BuildRequestTests(unittest.TestCase):
    def build(self, source: str, numbers: dict[str, str] | None = None, colors: dict[str, str] | None = None):
        return agsl_run.build_request(source, 200, 100, [0.0, 1.0], numbers or {}, colors or {})

    def test_size_and_time_are_filled_in(self) -> None:
        request, defaults = self.build(SHADER)
        self.assertEqual(request["uniforms"][0], {"name": "resolution", "kind": "float", "values": [200.0, 100.0]})
        self.assertEqual(request["timeUniform"], "time")
        self.assertEqual(request["times"], [0.0, 1.0])
        self.assertEqual(defaults, ["tint"])

    def test_still_shader_renders_one_frame(self) -> None:
        request, _ = self.build("uniform shader content;\nhalf4 main(float2 p) { return content.eval(p); }")
        self.assertEqual(request["times"], [0.0])
        self.assertEqual(request["uniforms"], [{"name": "content", "kind": "shader"}])

    def test_unknown_uniform_never_reaches_the_device(self) -> None:
        with self.assertRaisesRegex(agsl_run.ShaderError, "iTime"):
            self.build(SHADER, numbers={"iTime": "1"})

    def test_wrong_component_count(self) -> None:
        with self.assertRaisesRegex(agsl_run.ShaderError, "needs 2"):
            self.build(SHADER, numbers={"resolution": "1"})

    def test_unsupported_type_is_left_to_the_compiler(self) -> None:
        request, _ = self.build("uniform sampler2D image;\nhalf4 main(float2 p) { return half4(1.0); }")
        self.assertEqual(request["uniforms"], [])

    def test_color_needs_layout(self) -> None:
        with self.assertRaisesRegex(agsl_run.ShaderError, r"layout\(color\)"):
            self.build("uniform half4 tint;\nhalf4 main(float2 p) { return tint; }", colors={"tint": "#FF0000"})


class CompileFindingTests(unittest.TestCase):
    def test_line_numbers_are_kept(self) -> None:
        message = "error: 3: unknown identifier 'x'\n    return x;\n           ^\nerror: 5: expected ';'\n2 errors\n"
        self.assertEqual(
            agsl_run.compile_findings(message),
            [{"line": 3, "message": "unknown identifier 'x'"}, {"line": 5, "message": "expected ';'"}],
        )

    def test_message_without_a_line(self) -> None:
        self.assertEqual(agsl_run.compile_findings("missing 'main' function"), [{"line": 1, "message": "missing 'main' function"}])


@unittest.skipIf(os.name == "nt", "the fake adb is a POSIX script")
class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        adb = self.dir / "adb"
        adb.write_text(FAKE_ADB.format(python=sys.executable), encoding="utf-8")
        adb.chmod(0o755)
        self.shader = self.dir / "effect.agsl"
        self.shader.write_text(SHADER, encoding="utf-8")
        self.env = {
            **os.environ,
            "ADB": str(adb),
            "FAKE_DEVICES": "emulator-5554\tdevice",
            "FAKE_REQUEST": str(self.dir / "request.json"),
            "FAKE_REPLY": "{}",
        }

    def run_cli(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, str(RUNNER), str(self.shader), "--out", str(self.dir / "out"), *args]
        return subprocess.run(command, env={**self.env, **env}, capture_output=True, text=True, check=False)

    def test_success_writes_one_png_per_time(self) -> None:
        frames = [{"time": t, "file": f"files/{t}.png", "flat": None} for t in (0, 0.5)]
        result = self.run_cli("--time", "0,0.5", FAKE_REPLY=json.dumps({"ok": True, "sdk": 35, "frames": frames}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(p.name for p in (self.dir / "out").iterdir()), ["effect-0.5s.png", "effect-0s.png"])
        self.assertEqual(json.loads((self.dir / "request.json").read_text())["source"], SHADER)

    def test_flat_frame_is_a_warning(self) -> None:
        reply = {"ok": True, "sdk": 35, "frames": [{"time": 0, "file": "f", "flat": "#00000000"}]}
        result = self.run_cli(FAKE_REPLY=json.dumps(reply))
        self.assertEqual(result.returncode, 0)
        self.assertIn("every pixel of effect.png is #00000000", result.stdout)

    def test_compile_error_exits_1_with_the_line(self) -> None:
        reply = {"ok": False, "stage": "compile", "message": "error: 4: type mismatch\n1 error"}
        result = self.run_cli(FAKE_REPLY=json.dumps(reply))
        self.assertEqual(result.returncode, 1)
        self.assertIn("effect.agsl:4: error: compile: type mismatch", result.stdout)

    def test_setup_problems_exit_2(self) -> None:
        self.assertEqual(self.run_cli(FAKE_DEVICES="").returncode, 2)
        several = self.run_cli(FAKE_DEVICES="a\tdevice;b\tdevice")
        self.assertEqual(several.returncode, 2)
        self.assertIn("--device", several.stderr)
        missing = self.run_cli(FAKE_PACKAGE="")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("installDebug", missing.stderr)


if __name__ == "__main__":
    unittest.main()
