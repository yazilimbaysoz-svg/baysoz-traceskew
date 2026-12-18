# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Deterministic text, JSON and SARIF 2.1.0 renderers. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import hashlib
import json

from . import __version__, ATTRIBUTION
from .model import RULES, Finding, Report

SCHEMA_URL = "https://json.schemastore.org/sarif-2.1.0.json"
REPOSITORY = "https://github.com/yazilimbaysoz-svg/baysoz-traceskew"


def _summary(report: Report) -> dict[str, int]:
    return {
        "traces": report.trace_count,
        "spans": report.span_count,
        "services": report.service_count,
        "constraints": report.constraint_count,
        "findings": len(report.findings),
    }


def _fingerprint(item: Finding) -> str:
    payload = "|".join(
        (item.rule_id, item.trace_id, item.path, item.message)
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def text_report(report: Report) -> str:
    """Render a deterministic, human-readable verdict."""
    lines = [
        f"baysoz-traceskew {__version__} — {ATTRIBUTION}",
        "verdict: " + ("PASS" if report.ok else "FAIL"),
        "summary: " + ", ".join(f"{key}={value}" for key, value in _summary(report).items()),
    ]
    for item in report.findings:
        lines.append(f"{item.rule_id} [{item.severity}] {item.path}: {item.message}")
        for key, value in item.evidence:
            lines.append(f"    {key}: {value}")
    if report.ok:
        lines.append("no causal or clock-skew defects detected")
    return "\n".join(lines) + "\n"


def json_report(report: Report) -> str:
    """Render the machine-readable report contract."""
    document = {
        "attribution": ATTRIBUTION,
        "schema": "baysoz-traceskew/report-v1",
        "version": __version__,
        "ok": report.ok,
        "summary": _summary(report),
        "findings": [
            {
                "ruleId": item.rule_id,
                "title": item.title,
                "severity": item.severity,
                "message": item.message,
                "traceId": item.trace_id,
                "location": item.path,
                "evidence": dict(item.evidence),
                "fingerprint": _fingerprint(item),
            }
            for item in report.findings
        ],
        "offsetsNs": dict(sorted(report.offsets_ns.items())),
    }
    return json.dumps(document, indent=2, sort_keys=False, ensure_ascii=False) + "\n"


def sarif_report(report: Report) -> str:
    """Render a SARIF 2.1.0 log suitable for CI ingestion."""
    rules = []
    for rule in RULES:
        rules.append(
            {
                "id": rule.rule_id,
                "name": rule.rule_id,
                "shortDescription": {"text": rule.title},
                "fullDescription": {"text": rule.description},
                "defaultConfiguration": {"level": rule.severity},
                "helpUri": REPOSITORY,
            }
        )
    results = []
    for item in report.findings:
        results.append(
            {
                "ruleId": item.rule_id,
                "level": item.severity,
                "message": {"text": item.message},
                "locations": [
                    {"logicalLocations": [{"name": item.path, "kind": "otlp-path"}]}
                ],
                "partialFingerprints": {"baysozTraceskewV1": _fingerprint(item)},
                "properties": {
                    "traceId": item.trace_id,
                    "evidence": dict(item.evidence),
                    "attribution": ATTRIBUTION,
                },
            }
        )
    document = {
        "$schema": SCHEMA_URL,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "baysoz-traceskew",
                        "version": __version__,
                        "informationUri": REPOSITORY,
                        "rules": rules,
                        "properties": {"attribution": ATTRIBUTION},
                    }
                },
                "results": results,
                "properties": {
                    "attribution": ATTRIBUTION,
                    "summary": _summary(report),
                },
            }
        ],
    }
    return json.dumps(document, indent=2, sort_keys=False, ensure_ascii=False) + "\n"


def format_report(report: Report, output_format: str) -> str:
    """Dispatch to a named renderer."""
    if output_format == "text":
        return text_report(report)
    if output_format == "json":
        return json_report(report)
    if output_format == "sarif":
        return sarif_report(report)
    raise ValueError(f"unsupported output format: {output_format}")
