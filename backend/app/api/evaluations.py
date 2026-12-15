from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from backend.app.qa.gate import QualityReport
from backend.app.schemas.execution import CoverageResult, ExecutionStatus
from backend.app.workflow.contracts import SCENARIOS, Analysis

EvaluationMode = Literal["live", "replay"]


class Detection(BaseModel):
    detected: int
    assessed: int
    rate: float | None


class ExecutionSummary(BaseModel):
    status: ExecutionStatus
    duration_seconds: float
    coverage: CoverageResult | None


class EvaluationCase(BaseModel):
    scenario: str
    run_id: str
    baseline_detected: bool
    baseline_assessed: bool
    combined_detected: bool
    combined_assessed: bool
    duration_seconds: float
    execution: dict[str, ExecutionSummary | None]
    gate: QualityReport


class EvaluationSummary(BaseModel):
    mode: EvaluationMode
    scenario_count: int
    baseline: Detection
    combined: Detection
    valid_generated_tests: int
    invalid_generated_tests: int
    false_positives_on_reference: int
    generated_tests_unassessed: int
    duration_seconds: float
    model_tokens: dict[str, int | None]
    scenarios: list[EvaluationCase]


class RecordedAnalysis(BaseModel):
    run: Analysis
    gate: QualityReport


def evaluation_router(directory: Path) -> APIRouter:
    router = APIRouter(prefix="/api/v1/evaluations", tags=["evaluations"])

    def load[T: BaseModel](path: Path, model: type[T]) -> T:
        try:
            return model.model_validate_json(path.read_bytes())
        except FileNotFoundError as exc:
            raise HTTPException(404, "Saved evaluation is unavailable.") from exc
        except (OSError, ValidationError) as exc:
            raise HTTPException(503, "Saved evaluation could not be read.") from exc

    @router.get("")
    def evaluations() -> list[EvaluationSummary]:
        results = []
        for mode in ("live", "replay"):
            path = directory / mode / "benchmark.json"
            try:
                summary = load(path, EvaluationSummary)
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                continue
            if summary.mode != mode:
                raise HTTPException(503, "Saved evaluation provenance does not match.")
            results.append(summary)
        return results

    @router.get("/{mode}/{scenario_id}")
    def recorded(mode: EvaluationMode, scenario_id: str) -> RecordedAnalysis:
        if scenario_id not in SCENARIOS:
            raise HTTPException(404, "Scenario is unavailable.")
        folder = directory / mode
        summary = load(folder / "benchmark.json", EvaluationSummary)
        entry = next((item for item in summary.scenarios if item.scenario == scenario_id), None)
        run = load(folder / f"{scenario_id}.json", Analysis)
        if (
            summary.mode != mode
            or run.origin != mode
            or run.scenario.id != scenario_id
            or entry is None
            or entry.run_id != str(run.run_id)
            or entry.gate.run_id != entry.run_id
            or entry.gate.origin != mode
            or entry.gate.scenario != scenario_id
        ):
            raise HTTPException(503, "Saved run and evaluation do not match.")
        return RecordedAnalysis(run=run, gate=entry.gate)

    return router
