# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Shared adversarial fixture builders. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json
from typing import Any

TRACE_A = "aa" * 16
TRACE_B = "bb" * 16


def sid(value: int) -> str:
    """Return a deterministic 8-byte span identifier."""
    return f"{value:016x}"


def span(
    identifier: int,
    *,
    parent: int | None = None,
    service: str = "svc-a",
    kind: str = "INTERNAL",
    start: int = 1_000_000,
    end: int = 2_000_000,
    trace: str = TRACE_A,
    attributes: list[dict[str, Any]] | None = None,
    links: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build one OTLP JSON span object."""
    record: dict[str, Any] = {
        "traceId": trace,
        "spanId": sid(identifier),
        "name": f"operation-{identifier}",
        "kind": kind,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
    }
    if parent is not None:
        record["parentSpanId"] = sid(parent)
    if attributes is not None:
        record["attributes"] = attributes
    if links is not None:
        record["links"] = links
    return record


def resource(service: str, spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Build one OTLP resourceSpans object."""
    return {
        "resource": {
            "attributes": [{"key": "service.name", "value": {"stringValue": service}}]
        },
        "scopeSpans": [{"scope": {"name": "test"}, "spans": spans}],
    }


def payload(*resources: dict[str, Any]) -> str:
    """Serialize a resourceSpans collection as an OTLP/HTTP JSON document."""
    return json.dumps({"resourceSpans": list(resources)}, ensure_ascii=False)
