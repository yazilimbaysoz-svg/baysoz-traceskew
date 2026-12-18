# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).

# Security policy

Maintained by **Baysöz Labs** (`baysozlabs@proton.me`).

## Scope

`baysoz-traceskew` processes telemetry exports that may originate from untrusted services.
The security boundary is the input document: no network calls, no subprocesses, no dynamic
code execution, no credentials and no local models are used.

## Hardening controls

- **Size bounds:** 64 MiB input, 400,000 structural JSON nodes, 64-level nesting depth,
  configurable `--max-spans` (default 20,000), 1 MB per string.
- **Parser strictness:** non-finite JSON constants (`NaN`, `Infinity`) are rejected;
  identifiers must be 16/32-character hex; timestamps must be uint64 nanoseconds.
- **No evaluation:** `json.loads` is the only deserializer. No `pickle`, `eval`, `exec`,
  `yaml.load` or shell invocation.
- **Deterministic output:** no environment-dependent paths, timestamps or random values
  enter reports; SHA-256 fingerprints are stable across hosts.
- **Safe rewriting:** `adjust` writes to an explicit `--output` path or stdout and never
  modifies the input file in place. Blocking defects prevent rewriting entirely.
- **Evidence redaction:** invalid identifier values are truncated to 120 characters in
  findings to avoid dumping large attacker-controlled blobs into CI logs.

## Reporting vulnerabilities

Email `baysozlabs@proton.me` with a minimal reproducible OTLP payload, the command used,
the observed output and the expected output. Do not open a public issue for an unpatched
vulnerability. Baysöz Labs aims to acknowledge reports within 72 hours.

## Supported versions

Only the latest release of `baysoz-traceskew` receives security fixes.

Baysöz Labs <baysozlabs@proton.me>
