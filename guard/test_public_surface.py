"""The public surface of the SDK holds no internal identifier and no mechanism word (guard/public_surface_guard.py).

The words are built at run time so this file stays clean under its own scan.
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SDK = Path(__file__).resolve().parents[1]
GUARD = SDK / "guard" / "public_surface_guard.py"


def _load():
    spec = importlib.util.spec_from_file_location("public_surface_guard", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(GUARD.is_file(), "the guard is only in the repository")
class PublicSurface(unittest.TestCase):
    def setUp(self):
        self.guard = _load()

    def test_the_sdk_tree_is_clean(self):
        hits, seen = self.guard.scan(SDK)
        self.assertEqual(hits, [])
        self.assertGreater(seen, 20)

    def test_each_package_would_fail_on_a_planted_word(self):
        planted = ["qa" + "sid_list_mail", "QA" + "SID_TOKEN", "x" + "25519", "maw" + "-seal/1", "libs" + "odium-wrappers", "key" + "gen()"]
        for package, name in (("typescript", "src/webhook.ts"), ("python", "majlisalwakeel/webhook.py"), ("spec", "openapi.yaml")):
            for word in planted:
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    target = root / package / name
                    target.parent.mkdir(parents=True)
                    target.write_text(f"// {word}\n", encoding="utf-8")
                    hits, seen = self.guard.scan(root)
                    self.assertEqual(seen, 1)
                    self.assertTrue(hits, f"{package}: {word!r} was not refused")

    def test_a_held_back_topic_word_is_refused_in_a_readme_only(self):
        word = "one-time " + "code"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "python").mkdir()
            (root / "python" / "README.md").write_text(word, encoding="utf-8")
            (root / "python" / "notes.txt").write_text(word, encoding="utf-8")
            hits, _ = self.guard.scan(root)
            self.assertEqual({h[0] for h in hits}, {"python/README.md"})

    def test_it_fails_when_nothing_is_scanned_or_an_anchor_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.guard.main(["--root", tmp]), 1)  # empty folder: nothing scanned
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.txt").write_text("fine", encoding="utf-8")
            self.assertEqual(self.guard.main(["--root", tmp]), 0)  # an unpacked artifact needs no anchors


if __name__ == "__main__":
    unittest.main()
