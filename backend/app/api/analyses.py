import os
from collections.abc import Callable
from hmac import compare_digest
from pathlib import Path
from threading import Lock
from time import sleep
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException
from pydantic import BaseModel, ConfigDict, SecretStr

from backend.app.qa.gate import QualityReport, quality_gate
from backend.app.qa.repository import DemoTarget
from backend.app.qa.runner import run_payment_tests
from backend.app.schemas.execution import TestExecutionResult
from backend.app.workflow.contracts import SCENARIOS, Analysis, Report, Scenario
from backend.app.workflow.graph import analyse
from backend.app.workflow.model import ModelClient


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str


class AnalysisAccepted(BaseModel):
    run_id: UUID
    status: str = "queued"


class AnalysisStore:
    def __init__(self, directory: Path):
        self.directory = directory
        self._lock = Lock()

    def save(self, run: Analysis) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / f"{run.run_id}.json"
        temporary = target.with_suffix(f".{uuid4().hex}.tmp")
        try:
            temporary.write_text(run.model_dump_json(indent=2), encoding="utf-8")
            for attempt in range(6):
                try:
                    with self._lock:
                        os.replace(temporary, target)
                    break
                except PermissionError as exc:
                    # A Windows sync or scanning process can briefly hold the file open.
                    if getattr(exc, "winerror", None) not in {5, 32, 33} or attempt == 5:
                        raise
                    sleep(0.05 * 2**attempt)
        finally:
            temporary.unlink(missing_ok=True)

    def read(self, run_id: UUID) -> Analysis:
        try:
            with self._lock:
                data = (self.directory / f"{run_id}.json").read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="analysis not found") from exc
        return Analysis.model_validate_json(data)


def analysis_router(
    model: ModelClient,
    store: AnalysisStore,
    execute: Callable[[DemoTarget, str, str | None], TestExecutionResult] = run_payment_tests,
    *,
    access_code: SecretStr | None = None,
    require_access_code: bool = False,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["analyses"])

    def perform(run: Analysis) -> None:
        try:
            analyse(run, model, store.save, execute=execute)
        except Exception as exc:
            current = store.read(run.run_id)
            current.errors.append(f"workflow interrupted: {type(exc).__name__}")
            current.status, current.stage = "error", "report"
            current.report = Report(
                outcome="inconclusive",
                reason="Workflow interrupted.",
                failing_tests=[],
                attempts=len(current.attempts),
            )
            store.save(current)

    @router.get("/scenarios")
    def scenarios() -> list[Scenario]:
        return list(SCENARIOS.values())

    @router.post("/analyses", status_code=202)
    def start(
        request: AnalysisRequest,
        background: BackgroundTasks,
        x_testpilot_access_code: str = Header(""),
    ) -> AnalysisAccepted:
        if require_access_code and not access_code:
            raise HTTPException(status_code=503, detail="Hosted analysis access is not configured.")
        if access_code and not compare_digest(
            x_testpilot_access_code.encode(), access_code.get_secret_value().encode()
        ):
            raise HTTPException(status_code=403, detail="A valid demo access code is required.")
        scenario = SCENARIOS.get(request.scenario_id)
        if scenario is None:
            raise HTTPException(status_code=422, detail="unknown payment scenario")
        run = Analysis(scenario=scenario, origin="live")
        store.save(run)
        background.add_task(perform, run)
        return AnalysisAccepted(run_id=run.run_id)

    @router.get("/analyses/{run_id}/quality")
    def analysis_quality(run_id: UUID) -> QualityReport:
        run = store.read(run_id)
        if run.status in {"queued", "running"}:
            raise HTTPException(status_code=409, detail="Analysis is still running.")
        return quality_gate(run)

    @router.get("/analyses/{run_id}")
    def get_analysis(run_id: UUID) -> Analysis:
        return store.read(run_id)

    return router
