#!/usr/bin/env python3
"""The sample app must ship the same AGSL snippets as the skill."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNIPPETS = ROOT / "skills" / "compose-agsl" / "references" / "snippets"
SAMPLE = ROOT / "sample" / "src" / "main" / "assets" / "shaders"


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


if __name__ == "__main__":
    unittest.main()
