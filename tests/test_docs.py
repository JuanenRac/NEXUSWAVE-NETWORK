"""NEXUSWAVE-NETWORK - the documentation stays in step with the code.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import dataclasses
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.link import LinkConfig
from nexuswave_network.media import MediaConfig

DOCS = ROOT / "docs"


class DocumentationTest(unittest.TestCase):
    def test_every_setting_is_documented_with_its_default(self):
        text = (DOCS / "CONFIGURATION.md").read_text(encoding="utf-8")
        for field in dataclasses.fields(LinkConfig):
            with self.subTest(field.name):
                self.assertIn(f"| `{field.name}` | {field.default} |", text)

    def test_every_media_setting_is_documented_with_its_default(self):
        text = (DOCS / "CONFIGURATION.md").read_text(encoding="utf-8")
        for field in dataclasses.fields(MediaConfig):
            default = "required" if field.default is dataclasses.MISSING else field.default
            with self.subTest(field.name):
                self.assertIn(f"| `{field.name}` | {default} |", text)

    def test_the_example_file_holds_the_defaults(self):
        example = json.loads((DOCS / "link.config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example, dataclasses.asdict(LinkConfig()))

    def test_links_between_documents_resolve(self):
        for path in DOCS.glob("*.md"):
            for target in re.findall(r"\]\(([^)#:]+)\)", path.read_text(encoding="utf-8")):
                with self.subTest(f"{path.name} -> {target}"):
                    self.assertTrue((path.parent / target).is_file())


if __name__ == "__main__":
    unittest.main()
