#!/usr/bin/env python3
"""Public-surface scan of the SDK: fails if a file a customer can read holds an internal identifier or a mechanism word.

    python3 guard/public_surface_guard.py               the source tree (superset of what is published)
    python3 guard/public_surface_guard.py --root DIR    an unpacked tarball, wheel or sdist

Two lists, both words and patterns only (this file says nothing about what a word stands for):
  INTERNAL   every text file: internal product, effect and tool names, environment variables, key and cipher primitives.
  MAIL       the files that speak about agent mail (READMEs, package metadata, the webhook module, its tests and vectors):
             the held-back-topic word list shared with the site (mail_surface_words.json, copied from the site guard).

It fails when no file is scanned or an anchor file is missing, so a rename cannot make it pass by scanning nothing.
Planted-word tests: guard/test_public_surface.py.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SDK = HERE.parent

INTERNAL = [
    r"qasid", r"x25519", r"maw-seal", r"\bMAWS1\b", r"xchacha", r"libsodium", r"\bpynacl\b", r"\bnacl\b",
    r"crypto_(box|aead|secretbox)", r"key[- ]?pairs?\b", r"\bkeygen\b", r"open_?sealed",
    r"register\w*[_ ](agent[_ ])?(public[_ ])?keys?\b", r"public_key_b64", r"sealed (to|for) ", r"in chunks",
    r"\b(un)?seal(s|ed|ing)? (the |each |a |your )?(mail|message|blob|envelope)s?",
]
_INTERNAL_RE = [(p, re.compile(p, re.I)) for p in INTERNAL]
_WORDS = json.loads((HERE / "mail_surface_words.json").read_text(encoding="utf-8"))["patterns"]
_MAIL_RE = [(p, re.compile(p, re.I)) for p in _WORDS]

SKIP_DIRS = {"node_modules", "target", "__pycache__", ".venv", ".git", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
MAX_BYTES = 4_000_000


def is_mail_file(rel: Path) -> bool:
    name = rel.name.lower()
    return name in {"readme.md", "package.json", "pyproject.toml"} or "webhook" in rel.as_posix().lower()


def files(root: Path):
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if not f.is_file() or SKIP_DIRS & set(rel.parts[:-1]) or rel.as_posix().startswith("guard/") or f.stat().st_size > MAX_BYTES:
            continue
        try:
            text = f.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue  # binary: wasm, images, video
        if "\0" in text:
            continue
        yield rel, text


def scan_text(text: str, mail: bool) -> list[tuple[str, str]]:
    pats = _INTERNAL_RE + (_MAIL_RE if mail else [])
    return [(p, m.group(0)) for p, rx in pats for m in rx.finditer(text)]


def scan(root: Path = SDK) -> tuple[list[tuple[str, str, str]], int]:
    """([(path, pattern, matched text)], number of files scanned)."""
    hits, seen = [], 0
    for rel, text in files(root):
        seen += 1
        hits += [(rel.as_posix(), p, m) for p, m in scan_text(text, is_mail_file(rel))]
    return hits, seen


def main(argv: list[str]) -> int:
    root, anchors = SDK, True
    if argv[:1] == ["--root"] and len(argv) == 2:
        root, anchors = Path(argv[1]), False
    elif argv:
        print(__doc__)
        return 2
    if not root.is_dir():
        print(f"no such folder: {root}", file=sys.stderr)
        return 2
    hits, seen = scan(root)
    missing = [a for a in ("README.md", "python/README.md", "typescript/README.md", "python/majlisalwakeel/webhook.py",
                           "typescript/src/webhook.ts") if anchors and not (root / a).is_file()]
    for path, pattern, matched in hits:
        print(f"{path}: {matched!r} ({pattern})")
    if missing:
        print("anchor files missing (the scan would pass over nothing): " + ", ".join(missing))
    if seen == 0:
        print("no files scanned")
    if hits or missing or seen == 0:
        return 1
    print(f"public surface is clean ({seen} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
