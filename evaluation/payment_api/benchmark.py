"""Compare the baseline and the generated suite across the three payment variants."""

import argparse
import json
from pathlib import Path
from time import monotonic

from backend.app.core.config import Settings
from backend.app.qa.gate import compare, compare_generated, quality_gate
from backend.app.qa.runner import run_payment_tests
from backend.app.qa.vercel_runner import VercelRunner
from backend.app.workflow.contracts import SCENARIOS, Analysis
from backend.app.workflow.graph import analyse
from backend.app.workflow.model import GeminiClient

from .prepare_scenarios import prepare_scenarios
from .replay import ReplayExecutor, ReplayModel
from .scoring import relevant_failure


def measure(run: Analysis, seconds: float) -> dict:
    baseline = compare(run, run.baseline_reference, run.baseline_candidate)
    attempt = run.attempts[-1] if run.attempts else None
    generated = compare_generated(run, attempt)
    relevant = [
        candidate.name
        for reference, candidate in generated.verified
        if relevant_failure(run.scenario.id, reference, candidate)
    ]
    gate = quality_gate(run)
    if gate.decision == "BLOCK" and not (baseline.verified or relevant):
        gate.decision = "REVIEW"
        gate.reasons = ["The benchmark could not tie the candidate assertion to the seeded defect."]
        gate.verified_failures = []
    pair_results = {
        "baseline_reference": run.baseline_reference,
        "baseline_candidate": run.baseline_candidate,
        "generated_reference": attempt.reference if attempt else None,
        "generated_candidate": attempt.candidate if attempt else None,
    }
    attempted_executions = [run.baseline_reference, run.baseline_candidate]
    for tried in run.attempts:
        attempted_executions.extend((tried.reference, tried.candidate))
    tokens = {}
    for field in ("input_tokens", "output_tokens", "total_tokens"):
        values = [getattr(call, field) for call in run.calls if getattr(call, field) is not None]
        tokens[field] = sum(values) if values and run.origin == "live" else None
    return {
        "scenario": run.scenario.id,
        "run_id": str(run.run_id),
        "origin": run.origin,
        "baseline_detected": bool(baseline.verified),
        "baseline_assessed": baseline.complete or bool(baseline.verified),
        "combined_detected": bool(baseline.verified or relevant),
        "combined_assessed": bool(baseline.verified or relevant)
        or (baseline.complete and generated.complete and not generated.verified),
        "relevant_generated_failures": relevant,
        "valid_generated_tests": generated.valid,
        "invalid_generated_tests": generated.invalid,
        "false_positives_on_reference": generated.reference_failures,
        "generation_attempts": len(run.attempts),
        "generated_tests_unassessed": max(
            0, len(run.plan.scenarios) - generated.valid - generated.invalid
        )
        if attempt and run.plan
        else 0,
        "duration_seconds": round(seconds, 3),
        "execution_duration_seconds": round(
            sum(execution.duration_seconds for execution in attempted_executions if execution), 3
        ),
        "execution": {
            name: {
                "status": result.status,
                "duration_seconds": result.duration_seconds,
                "coverage": result.coverage.model_dump() if result.coverage else None,
            }
            if result
            else None
            for name, result in pair_results.items()
        },
        "model_tokens": tokens,
        "gate": gate.model_dump(),
        "errors": run.errors,
    }


def benchmark(mode: str, output: Path) -> dict:
    revisions = prepare_scenarios()
    settings = Settings()
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    snapshots: dict[str, dict[str, str]] = {}
    for key, configured in SCENARIOS.items():
        started = monotonic()
        scenario = configured.model_copy(update={"candidate": revisions[key]})
        if mode == "live":
            model = GeminiClient(settings)
            execute = (
                VercelRunner(settings.runner_snapshot_id)
                if settings.runner == "vercel"
                else run_payment_tests
            )
        else:
            model = ReplayModel(key)
            execute = ReplayExecutor({scenario.reference, scenario.candidate}, model, snapshots)

        # Measure the baseline even when planning or test generation is unavailable.
        baseline_candidate = execute(scenario.target, scenario.candidate)
        baseline_reference = execute(scenario.target, scenario.reference)
        initial = Analysis(
            scenario=scenario,
            origin=mode,
            baseline_reference=baseline_reference,
            baseline_candidate=baseline_candidate,
        )
        run = analyse(initial, model, lambda snapshot: None, execute=execute)
        (output / f"{key}.json").write_text(run.model_dump_json(indent=2) + "\n", encoding="utf-8")
        rows.append(measure(run, monotonic() - started))

    result = summarize(mode, rows)
    (output / "benchmark.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def summarize(mode: str, rows: list[dict]) -> dict:
    def rate(name: str) -> dict:
        assessed = sum(row[f"{name}_assessed"] for row in rows)
        detected = sum(row[f"{name}_detected"] for row in rows)
        return {
            "detected": detected,
            "assessed": assessed,
            "rate": detected / len(rows) if assessed == len(rows) else None,
        }

    totals = {
        name: sum(row[name] for row in rows)
        for name in (
            "valid_generated_tests",
            "invalid_generated_tests",
            "false_positives_on_reference",
            "generated_tests_unassessed",
        )
    }
    return {
        "mode": mode,
        "comparison": "baseline_plus_live_ai"
        if mode == "live"
        else "baseline_plus_deterministic_replay",
        "scenario_count": len(rows),
        "baseline": rate("baseline"),
        "combined": rate("combined"),
        **totals,
        "duration_seconds": round(sum(row["duration_seconds"] for row in rows), 3),
        "model_tokens": {
            name: sum(values)
            if (
                values := [
                    row["model_tokens"][name]
                    for row in rows
                    if row["model_tokens"][name] is not None
                ]
            )
            else None
            for name in ("input_tokens", "output_tokens", "total_tokens")
        },
        "scenarios": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("replay", "live"), default="replay")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or Path("reports/evaluation") / args.mode
    report = benchmark(args.mode, output)
    for row in report["scenarios"]:
        print(
            f"{row['scenario']} {row['origin']} {row['gate']['decision']} "
            f"baseline={row['baseline_detected']} combined={row['combined_detected']}"
        )
    print(f"{report['comparison']} | baseline {report['baseline']} | combined {report['combined']}")
    print(output / "benchmark.json")
    return 0 if report["combined"]["assessed"] == report["scenario_count"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
