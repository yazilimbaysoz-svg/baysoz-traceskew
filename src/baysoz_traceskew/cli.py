# Baysöz Labs <baysozlabs@proton.me> — baysoz-traceskew (MIT License).
"""Command-line interface. Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from . import ATTRIBUTION, __version__
from .engine import AdjustError, Policy, analyze, adjust, load_payload
from .formatting import format_report
from .ingest import InputError
from .model import RULES

EXIT_CLEAN = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2


def _emit(text: str, destination: str) -> None:
    if destination == "-":
        sys.stdout.write(text)
        return
    with open(destination, "w", encoding="utf-8") as handle:
        handle.write(text)


def _add_common(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--max-skew-ms",
        type=int,
        default=100,
        metavar="MS",
        help="maximum tolerated cross-process clock spread in milliseconds (default: 100)",
    )
    command.add_argument(
        "--max-spans",
        type=int,
        default=20_000,
        metavar="N",
        help="maximum number of spans accepted per payload (default: 20000)",
    )
    command.add_argument(
        "--tolerance-ns",
        type=int,
        default=0,
        metavar="NS",
        help="same-service ordering tolerance in nanoseconds (default: 0)",
    )
    command.add_argument(
        "--allow-orphan-roots",
        action="store_true",
        help="do not flag parentSpanId references missing from the trace",
    )
    command.add_argument(
        "--output",
        default="-",
        metavar="PATH",
        help="write the report to PATH instead of standard output (use - for stdout)",
    )


def _policy(args: argparse.Namespace) -> Policy:
    return Policy(
        max_skew_ms=args.max_skew_ms,
        max_spans=args.max_spans,
        tolerance_ns=args.tolerance_ns,
        allow_orphan_roots=args.allow_orphan_roots,
        anchor_service=getattr(args, "anchor_service", None),
    )


def _analyze_command(args: argparse.Namespace) -> int:
    policy = _policy(args)
    report = analyze(load_payload(args.input), policy)
    _emit(format_report(report, args.format), args.output)
    return EXIT_CLEAN if report.ok else EXIT_FINDINGS


def _adjust_command(args: argparse.Namespace) -> int:
    result = adjust(load_payload(args.input), _policy(args))
    _emit(result, args.output)
    return EXIT_CLEAN


def _rules_command(args: argparse.Namespace) -> int:
    if args.format == "json":
        document = {
            "attribution": ATTRIBUTION,
            "version": __version__,
            "rules": [
                {
                    "id": rule.rule_id,
                    "title": rule.title,
                    "severity": rule.severity,
                    "description": rule.description,
                }
                for rule in RULES
            ],
        }
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    else:
        lines = [f"baysoz-traceskew rule catalogue {__version__} — {ATTRIBUTION}"]
        lines.extend(f"{rule.rule_id} [{rule.severity}] {rule.title}" for rule in RULES)
        text = "\n".join(lines) + "\n"
    _emit(text, args.output)
    return EXIT_CLEAN


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI parser with explicit Baysöz Labs attribution."""
    parser = argparse.ArgumentParser(
        prog="traceskew",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Offline OTLP trace causality and clock-skew conformance oracle\n"
            f"by {ATTRIBUTION}."
        ),
        epilog=(
            "Deterministic, dependency-light, no network calls.\n"
            f"Built by {ATTRIBUTION}."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"traceskew {__version__} — {ATTRIBUTION}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="analyze an OTLP/HTTP JSON trace file",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"Exit codes: 0 clean, 1 findings, 2 input error.\n{ATTRIBUTION}",
    )
    analyze_parser.add_argument("input", help="OTLP JSON path, or - for standard input")
    analyze_parser.add_argument(
        "--format",
        choices=("text", "json", "sarif"),
        default="text",
        help="report format (default: text)",
    )
    _add_common(analyze_parser)
    analyze_parser.set_defaults(func=_analyze_command)

    adjust_parser = subparsers.add_parser(
        "adjust",
        help="rewrite trace timestamps with minimal feasible clock offsets",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Never rewrites unsatisfiable or structurally invalid traces.\n"
            f"{ATTRIBUTION}"
        ),
    )
    adjust_parser.add_argument("input", help="OTLP JSON path, or - for standard input")
    adjust_parser.add_argument(
        "--anchor-service",
        metavar="NAME",
        help="service name whose clock is held at zero offset",
    )
    _add_common(adjust_parser)
    adjust_parser.set_defaults(func=_adjust_command)

    rules_parser = subparsers.add_parser(
        "rules",
        help="list the deterministic diagnostic catalogue",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"Rule identifiers are stable API.\n{ATTRIBUTION}",
    )
    rules_parser.add_argument(
        "--format", choices=("text", "json"), default="text", help="catalogue format"
    )
    rules_parser.add_argument("--output", default="-", metavar="PATH")
    rules_parser.set_defaults(func=_rules_command)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a deterministic process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (InputError, AdjustError, ValueError, OSError) as exc:
        print(f"traceskew: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
