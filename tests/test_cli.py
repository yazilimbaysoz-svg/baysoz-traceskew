# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""CLI contract tests. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from baysoz_traceskew.cli import main

from .helpers import payload, resource, span


def invoke(arguments: list[str]) -> tuple[int, str, str]:
    """Run main() in-process and capture its streams, including argparse exits."""
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = 0
    try:
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(arguments)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return code, stdout.getvalue(), stderr.getvalue()


class CliTests(unittest.TestCase):
    def test_version_attribution(self) -> None:
        code, output, _ = invoke(["--version"])
        self.assertEqual(code, 0)
        self.assertIn("traceskew 1.0.0", output)
        self.assertIn("Baysöz Labs <baysozlabs@proton.me>", output)

    def test_help_attribution(self) -> None:
        code, output, _ = invoke(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("Baysöz Labs <baysozlabs@proton.me>", output)
        code, output, _ = invoke(["analyze", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("Baysöz Labs <baysozlabs@proton.me>", output)

    def test_analyze_clean_exit_zero(self) -> None:
        document = payload(resource("svc-a", [span(1)]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clean.json"
            path.write_text(document, encoding="utf-8")
            code, output, _ = invoke(
                ["analyze", str(path), "--format", "json"]
            )
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(output)["ok"])

    def test_analyze_findings_exit_one(self) -> None:
        document = payload(resource("svc-a", [span(1, parent=2)]))
        with patch("sys.stdin", io.StringIO(document)):
            code, output, _ = invoke(["analyze", "-", "--format", "text"])
        self.assertNotEqual(code, 0)
        self.assertIn("TS003", output)

    def test_bad_input_exit_two(self) -> None:
        code, _, error = invoke(["analyze", "/nonexistent/trace.json"])
        self.assertEqual(code, 2)
        self.assertIn("traceskew:", error)

    def test_output_file(self) -> None:
        document = payload(resource("svc-a", [span(1)]))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "in.json"
            target = Path(directory) / "out.json"
            source.write_text(document, encoding="utf-8")
            code, _, _ = invoke(["analyze", str(source), "--output", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("PASS", target.read_text(encoding="utf-8"))

    def test_rules_json_catalogue(self) -> None:
        code, output, _ = invoke(["rules", "--format", "json"])
        self.assertEqual(code, 0)
        catalogue = json.loads(output)
        self.assertEqual(catalogue["attribution"], "Baysöz Labs <baysozlabs@proton.me>")
        self.assertTrue(catalogue["rules"])

    def test_adjust_writes_valid_document(self) -> None:
        document = payload(resource("svc-a", [span(1)]))
        with patch("sys.stdin", io.StringIO(document)):
            code, output, _ = invoke(["adjust", "-"])
        self.assertEqual(code, 0)
        self.assertIn("baysoz.adjusted.offset_ns", output)
