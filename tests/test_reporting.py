# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Report contract and SARIF tests. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json
import unittest

from baysoz_traceskew.engine import Policy, analyze
from baysoz_traceskew.formatting import format_report, sarif_report
from baysoz_traceskew.model import RULES

from .helpers import payload, resource, span


def defective_payload() -> str:
    """Build a trace with several independent defect classes."""
    return payload(
        resource(
            "svc-a",
            [
                span(1, start=5_000, end=1_000),
                span(2, parent=99),
                span(3, parent=3),
            ],
        )
    )


class ReportingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = analyze(defective_payload(), Policy())

    def test_json_report_is_stable_and_attributed(self) -> None:
        first = format_report(self.report, "json")
        second = format_report(self.report, "json")
        self.assertEqual(first, second)
        document = json.loads(first)
        self.assertEqual(document["attribution"], "Baysöz Labs <baysozlabs@proton.me>")
        self.assertEqual(document["summary"]["findings"], len(self.report.findings))
        self.assertTrue(all("fingerprint" in item for item in document["findings"]))

    def test_sarif_is_structurally_valid(self) -> None:
        document = json.loads(sarif_report(self.report))
        self.assertEqual(document["version"], "2.1.0")
        self.assertEqual(document["runs"][0]["tool"]["driver"]["name"], "baysoz-traceskew")
        catalogued = {rule.rule_id for rule in RULES}
        for result in document["runs"][0]["results"]:
            self.assertIn(result["ruleId"], catalogued)
            self.assertIn(result["level"], {"error", "warning"})
            self.assertTrue(result["message"]["text"])
            self.assertTrue(result["partialFingerprints"]["baysozTraceskewV1"])
        self.assertEqual(
            len(document["runs"][0]["results"]), len(self.report.findings)
        )

    def test_text_report_contains_verdict_and_attribution(self) -> None:
        text = format_report(self.report, "text")
        self.assertIn("verdict: FAIL", text)
        self.assertIn("Baysöz Labs <baysozlabs@proton.me>", text)
        self.assertIn("TS001", text)

    def test_clean_report_has_no_results(self) -> None:
        clean = analyze(payload(resource("svc-a", [span(1)])), Policy())
        document = json.loads(sarif_report(clean))
        self.assertEqual(document["runs"][0]["results"], [])
        self.assertIn("PASS", format_report(clean, "text"))

    def test_unknown_format_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            format_report(self.report, "xml")
