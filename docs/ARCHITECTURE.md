# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).

# Architecture

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`).

## System shape

`baysoz-traceskew` is a single-process, offline CLI and importable library. It has zero
runtime dependencies, performs no network I/O, and never loads a model or starts a
service. Python 3.13+ is the only runtime requirement.

```
OTLP/HTTP JSON (file or stdin)
        |
        v
  ingest.py       bounded json.loads -> structural guard -> normalized Span/Trace
        |
        v
  engine.py       per-trace graph: parents, links, causal class, local order
        |                     \
        |                      -> cross-process CLIENT/SERVER difference constraints
        v
  engine.py       Bellman-Ford over service clocks + minimal offsets + anchor shift
        |
        +--> analyze() -> Report -> formatting.py -> text | json | sarif
        |
        +--> adjust()  -> deep-copied OTLP JSON with causal timestamps + offset attributes
```

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `src/baysoz_traceskew/ingest.py` | 64 MiB byte cap, 400k-node structural budget, depth cap 64, strict ID/timestamp parsing, OTLP enum mapping, `FOLLOWS_FROM` attribute detection. |
| `src/baysoz_traceskew/model.py` | Frozen `Rule`, `Finding`, `Report` types and the stable `TS001`–`TS012` catalogue. |
| `src/baysoz_traceskew/engine.py` | Policy validation, graph construction, cycle detection, constraint generation, Bellman–Ford solver, offset normalization, safe rewriting. |
| `src/baysoz_traceskew/formatting.py` | Deterministic text, JSON and SARIF 2.1.0 renderers with SHA-256 fingerprints. |
| `src/baysoz_traceskew/cli.py` | argparse front end; exit 0 clean, 1 findings, 2 input/usage error. |

## Causal model

For a span `s` with parent `p` in the same trace:

- If `p.kind == PRODUCER` and `s.kind == CONSUMER`, or either span carries
  `baysoz.causal.type = follows_from` (aliases accepted), the edge is asynchronous.
  It is **not** used as a clock constraint; this mirrors the OpenTelemetry/Jaeger
  distinction and prevents queueing time from being misread as skew.
- If `p` and `s` share a service, the edge is intra-process: `s.start >= p.start` and
  `s.end <= p.end`, modulo `--tolerance-ns`.
- If services differ and `(p.kind, s.kind) == (CLIENT, SERVER)`, the observed intervals
  must satisfy, for the clock offsets of the two services `delta_p`, `delta_s`:

  ```
  delta_s - delta_p >= p.start - s.start
  delta_s - delta_p <= p.end   - s.end
  ```

  The lower bound is rewritten as `delta_p - delta_s <= -(p.start - s.start)`, so every
  constraint has the difference-bound form `delta_v - delta_u <= w`.
- If `p.start - s.start > p.end - s.end`, the SERVER span is longer than the CLIENT
  bracket and no clock offset can fix it (`TS007`).

All arithmetic is integer nanoseconds; no floating point enters decisions.

## Solver

Difference constraints are solved by Bellman–Ford with a virtual zero source
(`distance[service] = 0` initially). If a relaxation still changes a distance on pass
`|V| + 1`, a negative cycle exists; predecessor links identify the exact services in the
cycle and `TS008` is emitted with a proof-sized witness. Offsets are per service (a
clock belongs to a process/service, not to a single span), and adjusted spans carry
their service's offset.

Otherwise the minimal potentials are shifted so the smallest offset is zero, or so the
service named by `--anchor-service` has offset zero. The resulting spread is compared to
`--max-skew-ms`; exceeding it emits `TS009` with the two witness spans.

`adjust` refuses to rewrite traces with blocking defects (`TS001`, `TS002`, `TS004`,
`TS007`, `TS008`, `TS011`, `TS012`), deep-copies the document, applies offsets to
`startTimeUnixNano`/`endTimeUnixNano`, clamps to uint64, and appends an auditable
`baysoz.adjusted.offset_ns` attribute. Re-running `adjust` is idempotent in structure.

## Determinism contract

- Traces are processed in lexicographic `traceId` order.
- Findings are deduplicated and sorted by `(ruleId, traceId, path, message)`.
- Constraint edges are sorted before relaxation; tie-breaking uses span keys.
- JSON is emitted with fixed key order and `ensure_ascii=False`.
- SARIF fingerprints are SHA-256 over `ruleId|traceId|path|message`.

## Complexity and limits

For `n` spans and `m` cross-process constraints, graph checks are `O(n)` and Bellman–Ford
is `O(n * m)` per trace. Defaults cap payloads at 20,000 spans; operators can lower this
with `--max-spans`. Structural budget, depth cap and byte cap prevent hostile documents
from exhausting memory or recursion.

## Quality gates and tribunal

`uv venv`, `uv pip install -e .`, `uv pip install pytest`, `uv run pytest -q`,
`ruff check --select E,F,W,S,B .` and `semgrep --config p/default --error .` must all be
clean. After that, the Supreme Grand Jury Tribunal executes the built CLI against
adversarial corpora and requires a unanimous pass before release.

Baysöz Labs <baysozlabs@proton.me>
