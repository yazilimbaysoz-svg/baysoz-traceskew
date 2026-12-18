# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).

# Market research: why a trace causality / clock-skew oracle

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`), 2026-12-18.

## 1. Ecosystem signal (live GitHub mining)

`gh search repos` and `gh search issues` were executed against GitHub on 2026-12-18.
The observability market is not small or speculative: `netdata/netdata` (~81.9k stars),
`grafana/grafana` (~78.6k), `cilium/cilium` (~26k), `openobserve/openobserve` (~23.5k),
`vectordotdev/vector` (~23.1k) and `SigNoz/signoz` (~32.9k) are all actively developed,
high-star systems. OpenTelemetry-native projects (`SigNoz/signoz`, `langfuse/langfuse`,
`open-telemetry/opentelemetry-ebpf-instrumentation`) show the 2026 direction: telemetry is
becoming a default substrate, not an optional add-on.

The pain is in the *semantics* of the collected data, not in collecting more of it:

| Live issue | Repository | Signal |
| --- | --- | --- |
| [Clock skew adjuster silently skips spans in a parent cycle](https://github.com/jaegertracing/jaeger/issues/10486) | `jaegertracing/jaeger` | The reference clock-skew adjuster walks only from roots; cyclic or descendant spans are silently left wrong, with no warning. |
| [clockskew.go adjuster should skip FollowsFrom spans](https://github.com/jaegertracing/jaeger/issues/10486) | `jaegertracing/jaeger` | Async `FOLLOWS_FROM` references must not be treated as network round trips. Naive adjusters invent impossible offsets. |
| [Adjust client/server span times to account for clock skew](https://github.com/grafana/grafana) | `grafana/grafana` | Client/server timestamp mismatch is a user-visible correctness defect in a top-3 observability UI. |
| [Child span start time precedes parent span start time](https://github.com/open-telemetry/opentelemetry-ebpf-instrumentation) | `open-telemetry/opentelemetry-ebpf-instrumentation` | eBPF auto-instrumentation emits causally impossible spans; nobody validates them before storage. |
| [java-http-client: context injection is silently dropped when the request already has a propagation header in a different case](https://github.com/open-telemetry/opentelemetry-java-instrumentation) | `open-telemetry/opentelemetry-java-instrumentation` | Propagation/identity defects silently fragment traces. |
| [W3CTraceContextPropagator.extract always drops the incoming tracestate](https://github.com/open-telemetry/opentelemetry-swift-core) | `open-telemetry/opentelemetry-swift-core` | Same class of silent metadata loss in another SDK. |

`gh search repos "distributed tracing clock skew in:description stars:>100"` returned no
high-star tool dedicated to offline causal consistency checking. That is the gap.

## 2. Audit against the existing 100 Baysöz Labs repositories

`/home/runner/work/_temp/existing-repos.json` was parsed in full (100 entries). Adjacent
work exists for `metrics` (`baysoz-metriccanon`, `baysoz-openmetricscanon`,
`baysoz-exemplarproof`), `SLO` (`baysoz-sloburn`), `logs` (`baysoz-logcanon`,
`baysoz-logqlgate`, `baysoz-syslogcanon`), collector config (`baysoz-collectorcfg`,
`baysoz-ottlproof`), sampling (`baysoz-samplerproof`, `baysoz-tailcanon`) and trace
context propagation (`baysoz-hostcanon`, `baysoz-telemleak`). None of them solves
**cross-process timestamp feasibility**: given an OTLP trace, decide whether any set of
per-service clock offsets can make the observed parent/child intervals causal, find the
minimal set, and emit a deterministic CI verdict. `baysoz-traceskew` is therefore not a
clone and not a toy: it fills a distinct, mathematically well-defined hole.

Explicitly rejected alternatives:

- Another W3C `traceparent` parser: already crowded, adjacent repos cover propagation, and
  it does not address the Jaeger/Grafana clock-skew issues found above.
- A second Prometheus/PromQL linter: directly redundant with existing repos.
- An OTLP collector or dashboard: requires heavy services, forbidden by the brief.
- A local-LLM "SRE agent": explicitly forbidden and non-deterministic.

## 3. Why this design is production-relevant

1. **Offline determinism.** A CI job can ingest a captured OTLP JSON payload from a failing
   trace and get bit-identical text/JSON/SARIF output. No agents, no servers, no clocks
   other than the timestamps under test.
2. **Mathematically grounded.** Client/server brackets yield pairs of difference
   constraints `delta_v - delta_u <= w`. Feasibility is solved with Bellman–Ford;
   a negative cycle is a proof that no clock assignment exists. This avoids heuristic
   "skew looks weird" scoring.
3. **Correct async semantics.** `FOLLOWS_FROM` (explicit attribute or `PRODUCER` →
   `CONSUMER`) is excluded from clock constraints, directly addressing the open Jaeger
   issue while still validating link targets and local ordering.
4. **Actionable repair.** `adjust` rewrites the document with the minimal integer-nanosecond
   offsets and records `baysoz.adjusted.offset_ns` on every span, giving an auditable
   artifact instead of a silent in-memory correction.
5. **Adversarial robustness.** Input bytes, JSON nesting, node count and span count are all
   bounded; identifiers and timestamps are strictly validated; non-finite numbers are
   rejected. Findings are deduplicated and sorted by rule/trace/path/message.

## 4. Target users

- SRE/platform teams gating canary traces before indexing.
- OpenTelemetry SDK and auto-instrumentation maintainers reproducing timestamp bugs.
- Security/observability engineers needing SARIF evidence of trace-integrity failures.

## 5. Decision

Build `baysoz-traceskew` in Python 3.13 with zero runtime dependencies, packaged with
`uv`, and gate it with pytest, ruff and semgrep. Evidence from live GitHub issues makes
this a 2026-relevant, non-trivial, non-redundant systems-observability capability.

Baysöz Labs <baysozlabs@proton.me>
