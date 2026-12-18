# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Core causal and clock-skew oracle tests. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json
import unittest

from baysoz_traceskew.engine import AdjustError, Policy, adjust, analyze
from baysoz_traceskew.model import RULES

from .helpers import TRACE_A, payload, resource, sid, span


def rules(report: object) -> list[str]:
    """Return rule identifiers from a report in emitted order."""
    return [item.rule_id for item in report.findings]


class EngineTests(unittest.TestCase):
    def test_clean_client_server_bracket(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=1_000, end=2_000)]),
            resource("svc-b", [span(2, parent=1, kind="SERVER", start=1_100, end=1_900)]),
        )
        report = analyze(document)
        self.assertTrue(report.ok)
        self.assertEqual(report.constraint_count, 2)
        self.assertEqual(report.span_count, 2)
        self.assertEqual(report.service_count, 2)

    def test_local_order_violation(self) -> None:
        document = payload(
            resource(
                "svc-a",
                [
                    span(1, start=1_000, end=2_000),
                    span(2, parent=1, start=900, end=2_100),
                ],
            )
        )
        report = analyze(document)
        self.assertEqual(rules(report).count("TS006"), 2)

    def test_client_server_duration_bracket_is_unsatisfiable(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=1_000, end=2_000)]),
            resource("svc-b", [span(2, parent=1, kind="SERVER", start=500, end=2_500)]),
        )
        report = analyze(document)
        self.assertIn("TS007", rules(report))
        self.assertEqual(report.constraint_count, 0)

    def test_parent_cycle_is_reported_even_without_a_root(self) -> None:
        document = payload(
            resource(
                "svc-a",
                [
                    span(1, parent=2, start=1_000, end=1_500),
                    span(2, parent=1, start=1_000, end=1_500),
                ],
            )
        )
        report = analyze(document)
        self.assertEqual(rules(report), ["TS004"])

    def test_self_parent(self) -> None:
        document = payload(resource("svc-a", [span(1, parent=1)]))
        self.assertEqual(rules(analyze(document)), ["TS012"])

    def test_missing_parent_and_orphan_policy(self) -> None:
        document = payload(resource("svc-a", [span(1, parent=9)]))
        self.assertEqual(rules(analyze(document)), ["TS003"])
        self.assertEqual(
            rules(analyze(document, Policy(allow_orphan_roots=True))), []
        )

    def test_duplicate_span_identifier(self) -> None:
        document = payload(resource("svc-a", [span(7), span(7)]))
        self.assertEqual(rules(analyze(document)), ["TS002"])

    def test_invalid_timestamp(self) -> None:
        document = payload(resource("svc-a", [span(1, start=5_000, end=1_000)]))
        self.assertEqual(rules(analyze(document)), ["TS001"])

    def test_missing_link_target(self) -> None:
        document = payload(
            resource(
                "svc-a",
                [span(1, links=[{"traceId": TRACE_A, "spanId": sid(99)}])],
            )
        )
        self.assertEqual(rules(analyze(document)), ["TS010"])

    def test_valid_link_target(self) -> None:
        document = payload(
            resource(
                "svc-a",
                [
                    span(1),
                    span(2, links=[{"traceId": TRACE_A, "spanId": sid(1)}]),
                ],
            )
        )
        self.assertTrue(analyze(document).ok)

    def test_producer_consumer_follows_from_skips_clock_constraints(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="PRODUCER", start=1_000, end=2_000)]),
            resource(
                "svc-b",
                [span(2, parent=1, kind="CONSUMER", start=500, end=2_500)],
            ),
        )
        report = analyze(document)
        self.assertTrue(report.ok)
        self.assertEqual(report.constraint_count, 0)

    def test_explicit_follows_from_attribute(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=1_000, end=2_000)]),
            resource(
                "svc-b",
                [
                    span(
                        2,
                        parent=1,
                        kind="SERVER",
                        start=500,
                        end=2_500,
                        attributes=[
                            {
                                "key": "baysoz.causal.type",
                                "value": {"stringValue": "follows_from"},
                            }
                        ],
                    )
                ],
            ),
        )
        self.assertTrue(analyze(document).ok)

    def test_clock_spread_exceeds_budget(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=2_000, end=3_000)]),
            resource("svc-b", [span(2, parent=1, kind="SERVER", start=1_000, end=1_500)]),
        )
        report = analyze(document, Policy(max_skew_ms=0))
        self.assertEqual(rules(report), ["TS009"])
        self.assertIn("1000 ns", report.findings[0].message)

    def test_unsatisfiable_mutual_clock_offsets(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=1_000, end=2_000)]),
            resource(
                "svc-b",
                [
                    span(2, parent=1, kind="SERVER", start=1_800, end=2_100),
                    span(3, kind="CLIENT", start=1_000, end=2_000),
                ],
            ),
            resource(
                "svc-a",
                [span(4, parent=3, kind="SERVER", start=1_800, end=2_100)],
            ),
        )
        report = analyze(document)
        self.assertEqual(rules(report), ["TS008"])
        self.assertEqual(report.offsets_ns, {})

    def test_adjust_is_deterministic_and_repairs_causality(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=2_000, end=3_000)]),
            resource("svc-b", [span(2, parent=1, kind="SERVER", start=1_000, end=1_500)]),
        )
        first = adjust(document)
        second = adjust(document)
        self.assertEqual(first, second)
        repaired = json.loads(first)
        times = [
            item["startTimeUnixNano"]
            for group in repaired["resourceSpans"]
            for scope in group["scopeSpans"]
            for item in scope["spans"]
        ]
        self.assertEqual(sorted(times), ["2000", "2000"])
        attributes = repaired["resourceSpans"][1]["scopeSpans"][0]["spans"][0]["attributes"]
        self.assertEqual(attributes[0]["key"], "baysoz.adjusted.offset_ns")
        self.assertEqual(attributes[0]["value"]["intValue"], "1000")
        self.assertTrue(analyze(first).ok)

    def test_adjust_refuses_structural_defects(self) -> None:
        document = payload(resource("svc-a", [span(1, parent=2), span(2, parent=1)]))
        with self.assertRaises(AdjustError):
            adjust(document)

    def test_anchor_service_controls_offset_origin(self) -> None:
        document = payload(
            resource("svc-a", [span(1, kind="CLIENT", start=2_000, end=3_000)]),
            resource("svc-b", [span(2, parent=1, kind="SERVER", start=1_000, end=1_500)]),
        )
        result = json.loads(adjust(document, Policy(anchor_service="svc-b")))
        offsets = [
            item["attributes"][0]["value"]["intValue"]
            for group in result["resourceSpans"]
            for scope in group["scopeSpans"]
            for item in scope["spans"]
        ]
        self.assertEqual(offsets, ["-1000", "0"])

    def test_rule_catalogue_is_stable(self) -> None:
        self.assertEqual([rule.rule_id for rule in RULES], [rule.rule_id for rule in RULES])
        self.assertEqual(len({rule.rule_id for rule in RULES}), len(RULES))
        self.assertTrue(all(rule.severity in {"error", "warning"} for rule in RULES))
