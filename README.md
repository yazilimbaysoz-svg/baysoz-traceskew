# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).

# baysoz-traceskew

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-traceskew/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-traceskew/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Baysöz Labs](https://img.shields.io/badge/maintainer-Bays%C3%B6z%20Labs-baysozlabs%40proton.me-orange.svg)](mailto:baysozlabs@proton.me)

**Offline OTLP trace causality and clock-skew conformance oracle** built and maintained
by **Baysöz Labs** (`baysozlabs@proton.me`).

`baysoz-traceskew` decides whether a captured distributed trace is *physically possible*:
given client/server spans observed on different clocks, it solves for the minimal
per-service clock offsets that make every causal interval consistent, proves when no
such assignment exists, and emits deterministic text, JSON or SARIF 2.1.0 evidence.
It is a CLI and an importable Python 3.13+ library with **zero runtime dependencies**,
no network calls, no services and no local models.

## Why it exists

Jaeger's clock-skew adjuster has a live bug where cyclic spans are silently skipped;
Grafana has an open request to adjust client/server span times; OpenTelemetry
auto-instrumentation reports child spans starting before their parents. Collection is
solved, but **semantic validation of causal timing** is missing. This tool fills that
gap without duplicating the 100 prior Baysöz Labs observability utilities. See
[`docs/MARKET_RESEARCH.md`](docs/MARKET_RESEARCH.md).

## Install

```bash
uv venv
uv pip install -e .
uv run traceskew --version
```

From the published repository:

```bash
uv tool install git+https://github.com/yazilimbaysoz-svg/baysoz-traceskew.git
```

## CLI

```text
$ traceskew --version
traceskew 1.0.0 — Baysöz Labs <baysozlabs@proton.me>

$ traceskew --help
usage: traceskew [-h] [--version] {analyze,adjust,rules} ...

Offline OTLP trace causality and clock-skew conformance oracle
by Baysöz Labs <baysozlabs@proton.me>.

positional arguments:
  {analyze,adjust,rules}
    analyze             analyze an OTLP/HTTP JSON trace file
    adjust              rewrite trace timestamps with minimal feasible clock
                        offsets
    rules               list the deterministic diagnostic catalogue

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit

Deterministic, dependency-light, no network calls.
Built by Baysöz Labs <baysozlabs@proton.me>.
```

Commands:

- `traceskew analyze FILE|- [--format text|json|sarif] [--max-skew-ms MS] [--output PATH]`
- `traceskew adjust FILE|- [--anchor-service NAME] [--output PATH]`
- `traceskew rules [--format text|json]`

Exit codes: `0` clean, `1` findings, `2` input/usage error.

## Real CLI output

Clean client/server bracket:

```text
$ traceskew analyze clean.json
baysoz-traceskew 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
verdict: PASS
summary: traces=1, spans=2, services=2, constraints=2, findings=0
no causal or clock-skew defects detected
```

Adversarial trace (parent cycle, orphan parent, 1 s clock spread):

```text
$ traceskew analyze adversarial.json
baysoz-traceskew 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
verdict: FAIL
summary: traces=1, spans=5, services=2, constraints=2, findings=3
TS003 [warning] resourceSpans[1].scopeSpans[0].spans[2]: parentSpanId 0000000000000063 is missing from trace 4bf92f3577b34da6a3ce929d0e0e4736
    parentSpanId: 0000000000000063
TS004 [error] resourceSpans[0].scopeSpans[0].spans[1]: parent cycle among 2 spans: 4bf92f3577b34da6a3ce929d0e0e4736:0000000000000003, 4bf92f3577b34da6a3ce929d0e0e4736:0000000000000004
    cycleSize: 2
    spans: 4bf92f3577b34da6a3ce929d0e0e4736:0000000000000003, 4bf92f3577b34da6a3ce929d0e0e4736:0000000000000004
TS009 [warning] resourceSpans[1].scopeSpans[0].spans[0]: clock spread 1000000000 ns exceeds budget 100000000 ns between backend and frontend
    spreadNs: 1000000000
    budgetNs: 100000000
    maximumOffsetService: backend
    minimumOffsetService: frontend
```

SARIF and JSON are equally available:

```bash
traceskew analyze adversarial.json --format sarif > results.sarif
traceskew analyze adversarial.json --format json > results.json
```

`adjust` rewrites timestamps to the minimal feasible offsets and records an audit
attribute `baysoz.adjusted.offset_ns` on every span:

```json
{
  "key": "baysoz.adjusted.offset_ns",
  "value": { "intValue": "0" }
}
```

## Architecture

```text
OTLP/HTTP JSON (file or stdin)
        |
        v
  ingest.py       bounded parse -> strict ID/timestamp validation -> Span/Trace
        |
        v
  engine.py       parent graph, cycles, links, local order, FOLLOWS_FROM classes
        |                     \
        |                      -> CLIENT/SERVER difference constraints
        v
  engine.py       Bellman-Ford over service clocks -> offsets or negative-cycle proof
        |
        +--> analyze() -> Report -> text | JSON | SARIF 2.1.0
        +--> adjust()  -> rewritten OTLP JSON with audited offsets
```

Full details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Rules

| Rule | Severity | Meaning |
| --- | --- | --- |
| TS001 | error | Invalid timestamp interval |
| TS002 | error | Duplicate span identifier |
| TS003 | warning | Missing parent span |
| TS004 | error | Parent cycle |
| TS005 | error | Cross-trace parent reference |
| TS006 | error | Local order violation |
| TS007 | error | Client/server duration bracket violation |
| TS008 | error | Unsatisfiable clock constraints |
| TS009 | warning | Excessive clock skew |
| TS010 | warning | Missing link target |
| TS011 | error | Invalid identifier |
| TS012 | error | Self parent |

Run `traceskew rules --format json` for the machine-readable catalogue.

## Library API

```python
from baysoz_traceskew import Policy, adjust, analyze

report = analyze(otlp_json_text, Policy(max_skew_ms=50))
if not report.ok:
    print([item.rule_id for item in report.findings])

repaired_json = adjust(otlp_json_text, Policy(anchor_service="frontend"))
```

## Quality gates

`uv run pytest -q`, `ruff check --select E,F,W,S,B .` and
`semgrep --config p/default --error .` all report zero defects.

## Attribution and license

MIT licensed. Built by **Baysöz Labs** — `baysozlabs@proton.me`.
No legal entity suffix is used. See [`LICENSE`](LICENSE) and
[`SECURITY.md`](SECURITY.md).

Baysöz Labs <baysozlabs@proton.me>
