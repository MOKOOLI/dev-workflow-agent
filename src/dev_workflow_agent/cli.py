"""Command-line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dev_workflow_agent import __version__
from dev_workflow_agent.analyzer import analyze_file
from dev_workflow_agent.report import to_json, to_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="devworkflow", description="Analyze CI logs and produce evidence-backed diagnostic reports.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    analyze = subparsers.add_parser("analyze", help="Analyze a local CI log file.")
    analyze.add_argument("log_file", type=Path)
    analyze.add_argument("--format", choices=("markdown", "json"), default="markdown")
    analyze.add_argument("--output", type=Path, help="Write the report to this path.")
    analyze.add_argument("--max-findings", type=int, default=50)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        findings = analyze_file(args.log_file, max_findings=args.max_findings)
        report = to_json(findings) if args.format == "json" else to_markdown(findings, source=str(args.log_file))
        if args.output:
            args.output.write_text(report + "\n", encoding="utf-8")
        else:
            print(report)
        return 0
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"devworkflow: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
