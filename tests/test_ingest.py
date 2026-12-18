# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Ingestion hardening tests. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json
import unittest

from baysoz_traceskew.engine import Policy
from baysoz_traceskew.ingest import InputError, parse_payload

from .helpers import TRACE_A, payload, resource, sid, span


class IngestTests(unittest.TestCase):
    def test_normalizes_uppercase_identifiers_and_string_timestamps(self) -> None:
        record = span(1, trace=TRACE_A.upper())
        record["spanId"] = record["spanId"].upper()
        result = parse_payload(payload(resource("svc-a", [record])), Policy())
        self.assertEqual(len(result.findings), 0)
        parsed = result.traces[0].spans[0]
        self.assertEqual(parsed.trace_id, TRACE_A)
        self.assertEqual(parsed.span_id, sid(1))
        self.assertEqual(parsed.start_ns, 1_000_000)

    def test_rejects_non_finite_json_constants(self) -> None:
        with self.assertRaises(InputError):
            parse_payload('{"resourceSpans": NaN}', Policy())

    def test_rejects_non_object_document(self) -> None:
        with self.assertRaises(InputError):
            parse_payload("[1, 2, 3]", Policy())

    def test_rejects_excessive_span_count(self) -> None:
        document = json.dumps(
            {
                "resourceSpans": [
                    resource("svc-a", [span(index) for index in range(1, 12)])
                ]
            }
        )
        with self.assertRaises(InputError):
            parse_payload(document, Policy(max_spans=10))

    def test_rejects_deeply_nested_payload(self) -> None:
        nested: object = "leaf"
        for _ in range(80):
            nested = [nested]
        document = json.dumps({"resourceSpans": [], "junk": nested})
        with self.assertRaises(InputError):
            parse_payload(document, Policy())

    def test_reports_invalid_identifiers_without_aborting(self) -> None:
        record = span(2)
        record["spanId"] = "not-hex"
        result = parse_payload(payload(resource("svc-a", [record])), Policy())
        self.assertEqual([item.rule_id for item in result.findings], ["TS011"])
        self.assertEqual(result.traces[0].spans[0].span_id, "invalid-span-1")

    def test_service_name_defaults_to_unknown(self) -> None:
        empty_resource = {"scopeSpans": [{"spans": [span(3)]}]}
        result = parse_payload(payload(empty_resource), Policy())
        self.assertEqual(result.traces[0].spans[0].service, "unknown-service")

    def test_kind_accepts_numeric_otlp_enum(self) -> None:
        record = span(4, kind="SERVER")
        record["kind"] = 2
        result = parse_payload(payload(resource("svc-b", [record])), Policy())
        self.assertEqual(result.traces[0].spans[0].kind, "SERVER")
