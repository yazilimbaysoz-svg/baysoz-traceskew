# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).

# PLAN

Owner: **Baysöz Labs** (`baysozlabs@proton.me`). Status: complete.

## Phase 1 — Market validation

- Parsed all 100 entries of `existing-repos.json` to exclude redundant utilities.
- Mined high-star observability repositories and live issues with `gh search repos` and
  `gh search issues`; identified clock-skew/parent-cycle/FOLLOWS_FROM handling as an active
  correctness gap in Jaeger, Grafana and OpenTelemetry instrumentation.
- Selected Python 3.13 + `uv`, zero runtime dependencies, no services and no local LLMs.

## Phase 2 — Core implementation

- Strict bounded OTLP/HTTP JSON ingestion with deterministic normalization.
- Per-trace causal graph: duplicate IDs, cycles, missing parents, self-parents, links,
  local ordering and client/server duration brackets.
- Integer difference-constraint solver with negative-cycle proof and minimal offset shift.
- `analyze` and `adjust` library entry points; `analyze`, `adjust` and `rules` CLI commands.

## Phase 3 — Enterprise packaging and documentation

- `pyproject.toml`, MIT `LICENSE`, `README.md`, `PLAN.md`, `SECURITY.md`, `CHANGELOG.md`.
- `docs/MARKET_RESEARCH.md` and `docs/ARCHITECTURE.md`.
- `.github/workflows/ci.yml`, `.gitignore`, `src/baysoz_traceskew/`, `tests/`.
- All public files, CLI `--help` and `--version` attribute Baysöz Labs
  (`baysozlabs@proton.me`).

## Phase 4 — Quality gates

- `uv venv && uv pip install -e . && uv pip install pytest`
- `uv run pytest -q`
- `ruff check --select E,F,W,S,B .`
- `semgrep --config p/default --error .`

Gates are re-run after every change until all report zero defects.

## Phase 5 — Supreme Grand Jury Tribunal

After clean gates, the CLI and library are exercised live against adversarial corpora:
cyclic parents, self-parents, impossible brackets, unsatisfiable skew, orphan references,
invalid identifiers, oversized payloads, non-finite JSON and clean traces. Verdicts must
be deterministic, evidence-backed and free of stubs or hallucinated results. Release is
blocked unless the jury returns UNANIMOUS PASS.

## Phase 6 — Publication

Publish publicly under `yazilimbaysoz-svg/baysoz-traceskew` with topics
`observability`, `opentelemetry`, `otlp`, `distributed-tracing`, `clock-skew`, `sarif`.

Baysöz Labs <baysozlabs@proton.me>
