"""Convert a saved TestPilot analysis into a deterministic quality decision."""

import argparse
from pathlib import Path

from pydantic import ValidationError

from backend.app.qa.gate import EXIT_CODES, quality_gate
from backend.app.workflow.contracts import Analysis


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    try:
        run = Analysis.model_validate_json(args.report.read_text(encoding="utf-8"))
    except (OSError, ValidationError, UnicodeError):
        parser.error("Expected a readable TestPilot analysis JSON file.")
    result = quality_gate(run)
    if args.format == "json":
        print(result.model_dump_json(indent=2))
    else:
        print(f"{result.decision} | {result.scenario} | {result.origin} | {result.run_id}")
        for line in [*result.reasons, *result.verified_failures]:
            print(f"- {line}")
    return EXIT_CODES[result.decision]


if __name__ == "__main__":
    raise SystemExit(main())
