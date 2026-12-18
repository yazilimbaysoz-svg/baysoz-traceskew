# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Strict, bounded ingestion of OTLP/HTTP JSON traces. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .model import Finding

MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 64
MAX_NODES = 400_000
UINT64_MAX = (1 << 64) - 1

_KIND_NAMES = ("UNSPECIFIED", "INTERNAL", "SERVER", "CLIENT", "PRODUCER", "CONSUMER")
_CAUSAL_KEYS = ("baysoz.causal.type", "causal.type", "baysoz.link.kind")
_FOLLOWS_VALUES = frozenset({"follows_from", "follows-from", "followsfrom", "follows"})


class InputError(ValueError):
    """Raised for payloads that cannot be interpreted as OTLP JSON at all."""


@dataclass(frozen=True, slots=True)
class Span:
    """Normalized span record; ``raw`` points at the originating JSON object."""

    key: str
    span_id: str
    trace_id: str
    parent_id: str | None
    name: str
    kind: str
    service: str
    start_ns: int
    end_ns: int
    follows_from: bool
    link_keys: tuple[str, ...]
    path: str
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class Trace:
    """All spans sharing one traceId, in first-seen order."""

    trace_id: str
    spans: tuple[Span, ...]


@dataclass(frozen=True, slots=True)
class ParseResult:
    """Ingestion output: document, grouped traces and lexical diagnostics."""

    document: dict[str, Any]
    traces: tuple[Trace, ...]
    findings: tuple[Finding, ...]


class _Budget:
    __slots__ = ("nodes", "limit")

    def __init__(self, limit: int) -> None:
        self.nodes = 0
        self.limit = limit

    def take(self) -> None:
        self.nodes += 1
        if self.nodes > self.limit:
            raise InputError("payload exceeds the structural node budget")


def _reject_constant(token: str) -> None:
    raise InputError(f"non-finite JSON number is not permitted: {token}")


def _bounded(value: Any, path: str, depth: int, budget: _Budget) -> Any:
    budget.take()
    if depth > MAX_DEPTH:
        raise InputError(f"JSON nesting depth exceeds {MAX_DEPTH} at {path}")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise InputError(f"non-string object key at {path}")
            _bounded(item, f"{path}.{key}", depth + 1, budget)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _bounded(item, f"{path}[{index}]", depth + 1, budget)
    elif isinstance(value, str):
        if len(value) > 1_000_000:
            raise InputError(f"oversized JSON string at {path}")
    elif isinstance(value, bool) or value is None or isinstance(value, (int, float)):
        return value
    else:
        raise InputError(f"unsupported JSON value at {path}")
    return value


def _as_uint64(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.isascii() and value.isdigit():
        number = int(value)
    else:
        return None
    if number < 1 or number > UINT64_MAX:
        return None
    return number


def _as_hex(value: Any, length: int) -> str | None:
    if not isinstance(value, str) or len(value) != length:
        return None
    normalized = value.lower()
    if all(char in "0123456789abcdef" for char in normalized):
        return normalized
    return None


def _string_value(item: Any) -> str | None:
    if not isinstance(item, dict):
        return None
    value = item.get("stringValue")
    return value if isinstance(value, str) else None


def _attributes(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _service_name(resource: Any) -> str:
    if not isinstance(resource, dict):
        return "unknown-service"
    for item in _attributes(resource.get("attributes")):
        if item.get("key") == "service.name":
            name = _string_value(item.get("value"))
            if name:
                return name
    return "unknown-service"


def _kind(value: Any) -> str:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(_KIND_NAMES):
        return _KIND_NAMES[value]
    if isinstance(value, str):
        upper = value.upper()
        if upper in _KIND_NAMES:
            return upper
    return "UNSPECIFIED"


def _follows_from(attributes: Any) -> bool:
    for item in _attributes(attributes):
        key = item.get("key")
        raw = item.get("value")
        if key in _CAUSAL_KEYS and _string_value(raw) in _FOLLOWS_VALUES:
            return True
        if key == "baysoz.follows_from" and isinstance(raw, dict) and raw.get("boolValue") is True:
            return True
    return False


def parse_document(document: dict[str, Any], policy: Any) -> ParseResult:
    """Normalize an already bounded OTLP document into traces and findings."""
    findings: list[Finding] = []
    groups: dict[str, list[Span]] = {}
    surrogate = 0
    span_count = 0

    for r_index, resource_span in enumerate(document["resourceSpans"]):
        if not isinstance(resource_span, dict):
            raise InputError(f"resourceSpans[{r_index}] must be an object")
        service = _service_name(resource_span.get("resource"))
        scope_spans = resource_span.get("scopeSpans")
        if not isinstance(scope_spans, list):
            continue
        for s_index, scope_span in enumerate(scope_spans):
            if not isinstance(scope_span, dict):
                raise InputError(f"scopeSpans[{s_index}] must be an object")
            spans = scope_span.get("spans")
            if not isinstance(spans, list):
                continue
            for p_index, raw in enumerate(spans):
                if not isinstance(raw, dict):
                    raise InputError(f"spans[{p_index}] must be an object")
                span_count += 1
                if span_count > policy.max_spans:
                    raise InputError(f"payload exceeds --max-spans={policy.max_spans}")
                base = f"resourceSpans[{r_index}].scopeSpans[{s_index}].spans[{p_index}]"
                trace_id = _as_hex(raw.get("traceId"), 32)
                if trace_id is None:
                    surrogate += 1
                    trace_id = f"invalid-trace-{surrogate}"
                    findings.append(
                        Finding(
                            "TS011",
                            "traceId is not a 16-byte hexadecimal identifier",
                            trace_id,
                            f"{base}.traceId",
                            (("field", "traceId"), ("value", repr(raw.get("traceId"))[:120])),
                        )
                    )
                span_id = _as_hex(raw.get("spanId"), 16)
                if span_id is None:
                    surrogate += 1
                    span_id = f"invalid-span-{surrogate}"
                    findings.append(
                        Finding(
                            "TS011",
                            "spanId is not an 8-byte hexadecimal identifier",
                            trace_id,
                            f"{base}.spanId",
                            (("field", "spanId"), ("value", repr(raw.get("spanId"))[:120])),
                        )
                    )
                raw_parent = raw.get("parentSpanId")
                parent_id: str | None
                if raw_parent is None or raw_parent == "":
                    parent_id = None
                else:
                    parent_id = _as_hex(raw_parent, 16)
                    if parent_id is None:
                        surrogate += 1
                        parent_id = f"invalid-span-{surrogate}"
                        findings.append(
                            Finding(
                                "TS011",
                                "parentSpanId is not an 8-byte hexadecimal identifier",
                                trace_id,
                                f"{base}.parentSpanId",
                                (("field", "parentSpanId"), ("value", repr(raw_parent)[:120])),
                            )
                        )
                start = _as_uint64(raw.get("startTimeUnixNano")) or 0
                end = _as_uint64(raw.get("endTimeUnixNano")) or 0
                link_keys: list[str] = []
                for l_index, link in enumerate(_attributes(raw.get("links"))):
                    link_trace = _as_hex(link.get("traceId"), 32)
                    link_span = _as_hex(link.get("spanId"), 16)
                    if link_trace is None or link_span is None:
                        surrogate += 1
                        findings.append(
                            Finding(
                                "TS011",
                                "link endpoint is not a valid hexadecimal identifier",
                                trace_id,
                                f"{base}.links[{l_index}]",
                                (("field", "link"), ("value", repr(link)[:120])),
                            )
                        )
                        continue
                    link_keys.append(f"{link_trace}:{link_span}")
                name = raw.get("name")
                span = Span(
                    key=f"{trace_id}:{span_id}",
                    span_id=span_id,
                    trace_id=trace_id,
                    parent_id=parent_id,
                    name=name if isinstance(name, str) else "",
                    kind=_kind(raw.get("kind")),
                    service=service,
                    start_ns=start,
                    end_ns=end,
                    follows_from=_follows_from(raw.get("attributes")),
                    link_keys=tuple(link_keys),
                    path=base,
                    raw=raw,
                )
                groups.setdefault(trace_id, []).append(span)

    traces = tuple(
        Trace(trace_id=trace_id, spans=tuple(spans)) for trace_id, spans in groups.items()
    )
    return ParseResult(document=document, traces=traces, findings=tuple(findings))


def parse_payload(text: str, policy: Any) -> ParseResult:
    """Parse and normalize an OTLP/HTTP JSON trace payload with hard resource bounds."""
    if len(text.encode("utf-8")) > MAX_INPUT_BYTES:
        raise InputError("payload exceeds 64 MiB input limit")
    try:
        document = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, TypeError) as exc:
        raise InputError(f"invalid JSON document: {exc}") from exc
    _bounded(document, "$", 0, _Budget(MAX_NODES))
    if not isinstance(document, dict) or not isinstance(document.get("resourceSpans"), list):
        raise InputError("payload must be an object with a resourceSpans array")
    return parse_document(document, policy)
