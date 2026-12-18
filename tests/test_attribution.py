# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Repository-wide attribution and transparency checks. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIPPED_DIRECTORIES = frozenset(
    {"__pycache__", ".git", ".venv", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".semgrep"}
)
GENERATED_FILES = frozenset({"uv.lock"})
REQUIRED_TOKENS = ("Baysöz Labs", "baysozlabs@proton.me")


def public_files() -> list[Path]:
    """Enumerate every tracked-style public file in the project tree."""
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        parents = path.relative_to(ROOT).parent.parts
        if any(part in SKIPPED_DIRECTORIES for part in parents):
            continue
        if any(part.startswith(".") and part != ".github" for part in parents):
            continue
        if path.suffix == ".pyc" or path.name in GENERATED_FILES:
            continue
        files.append(path)
    return sorted(files)


class AttributionTests(unittest.TestCase):
    def test_public_tree_is_nontrivial(self) -> None:
        files = public_files()
        self.assertGreaterEqual(len(files), 15)

    def test_every_public_file_names_baysöz_labs(self) -> None:
        for path in public_files():
            content = path.read_text(encoding="utf-8")
            for token in REQUIRED_TOKENS:
                self.assertIn(token, content, f"{path.relative_to(ROOT)} is missing {token}")

    def test_no_legal_entity_suffixes(self) -> None:
        forbidden = tuple(
            "Baysöz Labs " + suffix for suffix in ("Holding", "Corp", "Corporation")
        )
        for path in public_files():
            content = path.read_text(encoding="utf-8")
            for token in forbidden:
                self.assertNotIn(token, content, f"{path.relative_to(ROOT)} contains {token}")
