# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Causal-graph analysis and clock-offset solving. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import copy
import json
import sys
from dataclasses import dataclass
from typing import Any

from .ingest import UINT64_MAX, InputError, Trace, parse_document, parse_payload
from .model import Finding, Report

_BLOCKING_RULES = frozenset({"TS001", "TS002", "TS004", "TS007", "TS008", "TS011", "TS012"})
_OFFSET_ATTRIBUTE = "baysoz.adjusted.offset_ns"


class AdjustError(ValueError):
    """Raised when a trace cannot be safely rewritten with adjusted timestamps."""


@dataclass(frozen=True, slots=True)
class Policy:
    """Deterministic analysis policy; all thresholds are explicit and integer-based."""

    max_skew_ms: int = 100
    max_spans: int = 20_000
    tolerance_ns: int = 0
    allow_orphan_roots: bool = False
    anchor_service: str | None = None

    def __post_init__(self) -> None:
        if self.max_skew_ms < 0:
            raise ValueError("max_skew_ms must be non-negative")
        if self.max_spans < 1:
            raise ValueError("max_spans must be at least 1")
        if self.tolerance_ns < 0:
            raise ValueError("tolerance_ns must be non-negative")

    @property
    def max_skew_ns(self) -> int:
        return self.max_skew_ms * 1_000_000


@dataclass(frozen=True, slots=True)
class _Analysis:
    report: Report
    parsed: Any


def load_payload(source: str) -> str:
    """Read OTLP JSON from a path or from ``-`` (standard input)."""
    if source == "-":
        return sys.stdin.read()
    try:
        with open(source, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {source!r}: {exc}") from exc


def _brief(values: list[str], limit: int = 6) -> str:
    ordered = sorted(values)
    if len(ordered) <= limit:
        return ", ".join(ordered)
    return ", ".join(ordered[:limit]) + f", ... (+{len(ordered) - limit} more)"


def _cycle_from(origin: str, parent_of: dict[str, str]) -> set[str]:
    ordered: list[str] = []
    current = origin
    while current not in ordered and current in parent_of and len(ordered) <= len(parent_of):
        ordered.append(current)
        current = parent_of[current]
    return set(ordered)


def _solve(
    nodes: frozenset[str], constraints: list[tuple[str, str, int]]
) -> tuple[dict[str, int], frozenset[str]]:
    """Bellman-Ford over difference constraints delta[v] - delta[u] <= weight."""
    edges = sorted(constraints)
    distance = {node: 0 for node in nodes}
    predecessor: dict[str, str] = {}
    changed_node: str | None = None
    for _ in range(len(nodes) + 1):
        changed_node = None
        for source, target, weight in edges:
            candidate = distance[source] + weight
            if distance[target] > candidate:
                distance[target] = candidate
                predecessor[target] = source
                changed_node = target
        if changed_node is None:
            return distance, frozenset()
    node = changed_node
    if node is None:
        return distance, frozenset()
    for _ in range(len(nodes)):
        if node not in predecessor:
            break
        node = predecessor[node]
    cycle = {node}
    current = predecessor.get(node)
    while current is not None and current not in cycle:
        cycle.add(current)
        current = predecessor.get(current)
    return {}, frozenset(cycle)


def _analyze_trace(
    trace: Trace, policy: Policy, known_keys: frozenset[str]
) -> tuple[list[Finding], dict[str, int], int]:
    findings: list[Finding] = []
    index: dict[str, Any] = {}
    services = {span.service for span in trace.spans}
    constraints: list[tuple[str, str, int]] = []
    for span in trace.spans:
        if span.key in index:
            findings.append(
                Finding(
                    "TS002",
                    f"duplicate spanId {span.span_id} in trace {trace.trace_id}",
                    trace.trace_id,
                    span.path,
                    (("spanId", span.span_id),),
                )
            )
            continue
        index[span.key] = span

    parent_of: dict[str, str] = {}
    for span in trace.spans:
        if span.start_ns == 0 or span.end_ns == 0 or span.end_ns < span.start_ns:
            findings.append(
                Finding(
                    "TS001",
                    f"invalid time interval start={span.start_ns} end={span.end_ns}",
                    trace.trace_id,
                    span.path,
                    (
                        ("start_ns", str(span.start_ns)),
                        ("end_ns", str(span.end_ns)),
                        ("duration_ns", str(span.end_ns - span.start_ns)),
                    ),
                )
            )
        for link_key in span.link_keys:
            if link_key not in known_keys:
                findings.append(
                    Finding(
                        "TS010",
                        f"link target {link_key} is not present in the ingested corpus",
                        trace.trace_id,
                        span.path,
                        (("link", link_key),),
                    )
                )
        if span.parent_id is None:
            continue
        if span.parent_id == span.span_id:
            findings.append(
                Finding(
                    "TS012",
                    f"span {span.span_id} declares itself as its parent",
                    trace.trace_id,
                    span.path,
                    (("spanId", span.span_id),),
                )
            )
            continue
        parent_key = f"{trace.trace_id}:{span.parent_id}"
        parent = index.get(parent_key)
        if parent is None:
            if not policy.allow_orphan_roots:
                findings.append(
                    Finding(
                        "TS003",
                        f"parentSpanId {span.parent_id} is missing from trace {trace.trace_id}",
                        trace.trace_id,
                        span.path,
                        (("parentSpanId", span.parent_id),),
                    )
                )
            continue
        if parent.trace_id != trace.trace_id:
            findings.append(
                Finding(
                    "TS005",
                    f"parentSpanId {span.parent_id} belongs to trace {parent.trace_id}",
                    trace.trace_id,
                    span.path,
                    (("parentSpanId", span.parent_id), ("parentTraceId", parent.trace_id)),
                )
            )
            continue
        parent_of[span.key] = parent.key
        follows_from = span.follows_from or (
            parent.kind == "PRODUCER" and span.kind == "CONSUMER"
        )
        if follows_from:
            continue
        if parent.service == span.service:
            if span.start_ns + policy.tolerance_ns < parent.start_ns:
                findings.append(
                    Finding(
                        "TS006",
                        f"child starts {parent.start_ns - span.start_ns} ns before parent",
                        trace.trace_id,
                        span.path,
                        (
                            ("childStartNs", str(span.start_ns)),
                            ("parentStartNs", str(parent.start_ns)),
                        ),
                    )
                )
            if span.end_ns > parent.end_ns + policy.tolerance_ns:
                findings.append(
                    Finding(
                        "TS006",
                        f"child ends {span.end_ns - parent.end_ns} ns after parent",
                        trace.trace_id,
                        span.path,
                        (
                            ("childEndNs", str(span.end_ns)),
                            ("parentEndNs", str(parent.end_ns)),
                        ),
                    )
                )
        elif parent.kind == "CLIENT" and span.kind == "SERVER":
            lower = parent.start_ns - span.start_ns
            upper = parent.end_ns - span.end_ns
            if lower > upper:
                findings.append(
                    Finding(
                        "TS007",
                        f"SERVER span duration exceeds CLIENT parent by {lower - upper} ns",
                        trace.trace_id,
                        span.path,
                        (
                            ("clientDurationNs", str(parent.end_ns - parent.start_ns)),
                            ("serverDurationNs", str(span.end_ns - span.start_ns)),
                        ),
                    )
                )
                continue
            constraints.append((parent.service, span.service, upper))
            constraints.append((span.service, parent.service, -lower))

    cycles: set[frozenset[str]] = set()
    color: dict[str, int] = {}
    for origin in sorted(index):
        if color.get(origin, 0) != 0:
            continue
        stack: list[tuple[str, bool]] = [(origin, False)]
        while stack:
            node, exiting = stack.pop()
            if exiting:
                color[node] = 2
                continue
            if color.get(node, 0) != 0:
                continue
            color[node] = 1
            stack.append((node, True))
            successor = parent_of.get(node)
            if successor is None:
                continue
            if color.get(successor, 0) == 1:
                cycles.add(frozenset(_cycle_from(successor, parent_of)))
            elif color.get(successor, 0) == 0:
                stack.append((successor, False))
    for cycle in sorted(cycles, key=lambda items: sorted(items)):
        representative = index[min(cycle)]
        findings.append(
            Finding(
                "TS004",
                f"parent cycle among {len(cycle)} spans: {_brief(list(cycle))}",
                trace.trace_id,
                representative.path,
                (("cycleSize", str(len(cycle))), ("spans", _brief(list(cycle), 12))),
            )
        )

    offsets: dict[str, int] = {}
    if constraints:
        offsets, unsat = _solve(frozenset(services), constraints)
        if unsat:
            path = min(
                (span for span in index.values() if span.service in unsat),
                key=lambda span: (span.path, span.key),
                default=trace.spans[0],
            ).path
            findings.append(
                Finding(
                    "TS008",
                    f"no clock assignment satisfies {len(constraints)} constraints; "
                    f"services in cycle: {_brief(list(unsat))}",
                    trace.trace_id,
                    path,
                    (
                        ("cycleSize", str(len(unsat))),
                        ("constraints", str(len(constraints))),
                        ("services", _brief(list(unsat), 12)),
                    ),
                )
            )
            offsets = {}
        else:
            anchor = policy.anchor_service if policy.anchor_service in offsets else None
            shift = -offsets[anchor] if anchor is not None else -min(offsets.values())
            offsets = {key: value + shift for key, value in offsets.items()}
            high = max(offsets.items(), key=lambda item: (item[1], item[0]))
            low = min(offsets.items(), key=lambda item: (item[1], item[0]))
            spread = high[1] - low[1]
            if spread > policy.max_skew_ns:
                path = min(
                    (span for span in index.values() if span.service == high[0]),
                    key=lambda span: span.path,
                ).path
                findings.append(
                    Finding(
                        "TS009",
                        f"clock spread {spread} ns exceeds budget {policy.max_skew_ns} ns "
                        f"between {high[0]} and {low[0]}",
                        trace.trace_id,
                        path,
                        (
                            ("spreadNs", str(spread)),
                            ("budgetNs", str(policy.max_skew_ns)),
                            ("maximumOffsetService", high[0]),
                            ("minimumOffsetService", low[0]),
                        ),
                    )
                )
    else:
        offsets = {service: 0 for service in services}
    return findings, offsets, len(constraints)


def _run(text: str, policy: Policy) -> _Analysis:
    parsed = parse_payload(text, policy)
    known_keys = frozenset(
        span.key for trace in parsed.traces for span in trace.spans
    )
    findings = list(parsed.findings)
    offsets: dict[str, int] = {}
    constraints = 0
    for trace in parsed.traces:
        trace_findings, trace_offsets, trace_constraints = _analyze_trace(
            trace, policy, known_keys
        )
        findings.extend(trace_findings)
        offsets.update(
            {f"{trace.trace_id}:{service}": value for service, value in trace_offsets.items()}
        )
        constraints += trace_constraints
    span_count = sum(len(trace.spans) for trace in parsed.traces)
    services = {span.service for trace in parsed.traces for span in trace.spans}
    report = Report(
        findings=tuple(sorted(set(findings), key=Finding.sort_key)),
        span_count=span_count,
        trace_count=len(parsed.traces),
        service_count=len(services),
        constraint_count=constraints,
        offsets_ns=offsets,
    )
    return _Analysis(report=report, parsed=parsed)


def analyze(text: str, policy: Policy | None = None) -> Report:
    """Analyze an OTLP JSON document and return a deterministic report."""
    return _run(text, policy or Policy()).report


def adjust(text: str, policy: Policy | None = None) -> str:
    """Rewrite OTLP JSON with causal clock offsets; refuses on blocking defects."""
    effective = policy or Policy()
    analysis = _run(text, effective)
    blocking = [item for item in analysis.report.findings if item.rule_id in _BLOCKING_RULES]
    if blocking:
        detail = "; ".join(f"{item.rule_id} at {item.path}" for item in blocking[:8])
        raise AdjustError(
            f"refusing to adjust trace with {len(blocking)} blocking findings: {detail}"
        )
    mirrored = copy.deepcopy(analysis.parsed.document)
    reparsed = parse_document(mirrored, effective)
    for trace in reparsed.traces:
        for span in trace.spans:
            offset = analysis.report.offsets_ns.get(f"{span.trace_id}:{span.service}", 0)
            start = min(max(span.start_ns + offset, 0), UINT64_MAX)
            end = min(max(span.end_ns + offset, 0), UINT64_MAX)
            span.raw["startTimeUnixNano"] = str(start)
            span.raw["endTimeUnixNano"] = str(end)
            existing = span.raw.get("attributes")
            attributes = (
                [item for item in existing if isinstance(item, dict)]
                if isinstance(existing, list)
                else []
            )
            attributes = [
                item
                for item in attributes
                if item.get("key") != _OFFSET_ATTRIBUTE
            ]
            attributes.append(
                {
                    "key": _OFFSET_ATTRIBUTE,
                    "value": {"intValue": str(offset)},
                }
            )
            span.raw["attributes"] = attributes
    return json.dumps(mirrored, ensure_ascii=False, indent=2) + "\n"
