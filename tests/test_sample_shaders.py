#!/usr/bin/env python3
"""The sample app must ship the same AGSL snippets as the skill."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNIPPETS = ROOT / "skills" / "compose-agsl" / "references" / "snippets"
SAMPLE = ROOT / "sample" / "src" / "main" / "assets" / "shaders"
CHECKER = ROOT / "skills" / "compose-agsl" / "scripts" / "agsl_check.py"
UI = ROOT / "sample" / "src" / "main" / "java" / "dev" / "alparslan" / "composeagsl" / "ui"
# Effects with their own host file, so --kotlin can compare the uniforms one to one.
HOSTS = {
    "metaballs.agsl": "MetaballsEffect.kt",
    "frosted_glass.agsl": "FrostedGlassEffect.kt",
    "dissolve.agsl": "DissolveEffect.kt",
}


class SampleShaderSyncTests(unittest.TestCase):
    def test_sample_assets_match_skill_snippets(self) -> None:
        snippet_files = sorted(path.name for path in SNIPPETS.glob("*.agsl"))
        sample_files = sorted(path.name for path in SAMPLE.glob("*.agsl"))
        self.assertEqual(snippet_files, sample_files)
        for name in snippet_files:
            self.assertEqual(
                (SNIPPETS / name).read_text(encoding="utf-8"),
                (SAMPLE / name).read_text(encoding="utf-8"),
                msg=f"{name} drifted between the skill and the sample",
            )

    def test_hosts_set_every_uniform(self) -> None:
        for shader, host in HOSTS.items():
            result = subprocess.run(
                [sys.executable, str(CHECKER), "--strict", str(SNIPPETS / shader), "--kotlin", str(UI / host)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
