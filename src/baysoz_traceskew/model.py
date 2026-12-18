# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Immutable data model and rule catalogue. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Severity = Literal["error", "warning"]


@dataclass(frozen=True, slots=True)
class Rule:
    """One deterministic diagnostic rule."""

    rule_id: str
    title: str
    severity: Severity
    description: str


RULES: tuple[Rule, ...] = (
    Rule(
        "TS001",
        "Invalid timestamp interval",
        "error",
        "A span end time precedes its start time, is zero/unset, or exceeds uint64 nanoseconds.",
    ),
    Rule(
        "TS002",
        "Duplicate span identifier",
        "error",
        "A trace contains two spans with the same spanId; the causal graph would be ambiguous.",
    ),
    Rule(
        "TS003",
        "Missing parent span",
        "warning",
        "A non-root span references a parentSpanId that is not present in the ingested trace.",
    ),
    Rule(
        "TS004",
        "Parent cycle",
        "error",
        "The parent relation contains a directed cycle; adjusters silently skip such spans.",
    ),
    Rule(
        "TS005",
        "Cross-trace parent reference",
        "error",
        "A span's parentSpanId resolves to a span in a different traceId.",
    ),
    Rule(
        "TS006",
        "Local order violation",
        "error",
        "Within one service, a child span starts before its parent or ends after its parent.",
    ),
    Rule(
        "TS007",
        "Client/server duration bracket violation",
        "error",
        "A SERVER span is longer than its CLIENT parent; no clock offset repairs the bracket.",
    ),
    Rule(
        "TS008",
        "Unsatisfiable clock constraints",
        "error",
        "Cross-process timing constraints contain a negative cycle (impossible skews).",
    ),
    Rule(
        "TS009",
        "Excessive clock skew",
        "warning",
        "The minimal feasible clock-offset spread exceeds the configured --max-skew-ms budget.",
    ),
    Rule(
        "TS010",
        "Missing link target",
        "warning",
        "A span link references an unknown span within the addressed trace.",
    ),
    Rule(
        "TS011",
        "Invalid identifier",
        "error",
        "A traceId or spanId is not the required lowercase/uppercase 16/32 hex-character form.",
    ),
    Rule(
        "TS012",
        "Self parent",
        "error",
        "A span declares itself as its parent.",
    ),
)

_RULE_INDEX = {rule.rule_id: rule for rule in RULES}


def get_rule(rule_id: str) -> Rule:
    """Return a catalogue entry, failing loudly on unknown identifiers."""
    return _RULE_INDEX[rule_id]


@dataclass(frozen=True, slots=True)
class Finding:
    """A single deterministic diagnostic produced by an analysis run."""

    rule_id: str
    message: str
    trace_id: str
    path: str
    evidence: tuple[tuple[str, str], ...] = ()

    @property
    def severity(self) -> Severity:
        return get_rule(self.rule_id).severity

    @property
    def title(self) -> str:
        return get_rule(self.rule_id).title

    def sort_key(self) -> tuple[str, str, str, str]:
        return (self.rule_id, self.trace_id, self.path, self.message)


@dataclass(frozen=True, slots=True)
class Report:
    """Analysis outcome with stable, reproducible ordering."""

    findings: tuple[Finding, ...]
    span_count: int
    trace_count: int
    service_count: int
    constraint_count: int
    offsets_ns: dict[str, int]

    @property
    def ok(self) -> bool:
        return not self.findings

    def by_rule(self, rule_id: str) -> tuple[Finding, ...]:
        """Return findings for one rule identifier."""
        return tuple(item for item in self.findings if item.rule_id == rule_id)
