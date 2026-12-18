# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).

# Changelog

All notable changes to `baysoz-traceskew` are documented here.
Maintained by **Baysöz Labs** (`baysozlabs@proton.me`).

## 1.0.0 — 2026-12-18

- Initial release by Baysöz Labs.
- Strict bounded OTLP/HTTP JSON ingestion with deterministic normalization.
- Twelve stable diagnostic rules (`TS001`–`TS012`) covering invalid timestamps, duplicate
  identifiers, cycles, orphan parents, local order violations, client/server bracket
  impossibility, clock-skew unsatisfiability, excessive spread, bad links and bad IDs.
- Bellman–Ford difference-constraint solver with negative-cycle witnesses and integer
  nanosecond offset assignment.
- `FOLLOWS_FROM` / `PRODUCER → CONSUMER` edges excluded from clock constraints.
- `analyze`, `adjust` and `rules` CLI commands; text, JSON and SARIF 2.1.0 output.
- Auditable clock-offset annotation on adjusted spans.
- pytest, ruff (`E,F,W,S,B`) and semgrep `p/default` gates.

Baysöz Labs <baysozlabs@proton.me>
