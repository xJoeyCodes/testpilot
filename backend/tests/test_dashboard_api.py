import json

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.api import analyses
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.workflow.contracts import SCENARIOS, Analysis


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_vercel_analysis_requires_the_configured_access_code(tmp_path, monkeypatch):
    monkeypatch.setattr(analyses, "analyse", lambda *args, **kwargs: None)
    app = create_app(
        Settings(
            _env_file=None,
            runner="vercel",
            access_code="synthetic-demo-code",
            allow_public_analyses=False,
        ),
        reports_dir=tmp_path,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        request = {"scenario_id": "payment-1"}
        denied = await client.post("/api/v1/analyses", json=request)
        assert denied.status_code == 403 and not list(tmp_path.iterdir())
        accepted = await client.post(
            "/api/v1/analyses",
            json=request,
            headers={"X-TestPilot-Access-Code": "synthetic-demo-code"},
        )
        assert accepted.status_code == 202


@pytest.mark.anyio
@pytest.mark.parametrize("access_code", [None, "synthetic-demo-code"])
async def test_public_vercel_analysis_accepts_requests_without_a_code(
    tmp_path, monkeypatch, access_code
):
    monkeypatch.setattr(analyses, "analyse", lambda *args, **kwargs: None)
    app = create_app(
        Settings(
            _env_file=None,
            runner="vercel",
            access_code=access_code,
            allow_public_analyses=True,
        ),
        reports_dir=tmp_path,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        accepted = await client.post("/api/v1/analyses", json={"scenario_id": "payment-1"})
        assert accepted.status_code == 202
        run = await client.get(f"/api/v1/analyses/{accepted.json()['run_id']}")
        assert run.status_code == 200


def test_analysis_store_retries_windows_file_sharing_error(tmp_path, monkeypatch):
    store = analyses.AnalysisStore(tmp_path)
    run = Analysis(scenario=SCENARIOS["payment-1"])
    store.save(run)
    replace = analyses.os.replace
    attempts = 0

    def busy_file(source, target):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            assert Analysis.model_validate_json(target.read_bytes()).status == "queued"
            locked = PermissionError("Sharing violation")
            locked.winerror = 32
            raise locked
        replace(source, target)

    monkeypatch.setattr(analyses.os, "replace", busy_file)
    monkeypatch.setattr(analyses, "sleep", lambda _: None)
    run.status = "completed"
    store.save(run)
    assert attempts == 2
    assert store.read(run.run_id).status == "completed"
    assert list(tmp_path.iterdir()) == [tmp_path / f"{run.run_id}.json"]


@pytest.mark.anyio
async def test_saved_dashboard_runs_and_quality(tmp_path):
    run = Analysis(scenario=SCENARIOS["payment-1"], origin="replay", status="completed")
    analyses = tmp_path / "analyses"
    analyses.mkdir()
    (analyses / f"{run.run_id}.json").write_text(run.model_dump_json(), encoding="utf-8")

    async with AsyncClient(
        transport=ASGITransport(app=create_app(reports_dir=analyses)), base_url="http://test"
    ) as client:
        assert (await client.get("/api/v1/evaluations")).json() == []
        assert (await client.get("/api/v1/evaluations/replay/payment-1")).status_code == 404
        gate = await client.get(f"/api/v1/analyses/{run.run_id}/quality")
        assert gate.status_code == 200
        decision = gate.json()
        assert decision["decision"] == "REVIEW"

        directory = tmp_path / "evaluation" / "replay"
        directory.mkdir(parents=True)
        (directory / "payment-1.json").write_text(run.model_dump_json(), encoding="utf-8")
        fields = {
            "mode": "replay",
            "scenario_count": 1,
            "duration_seconds": 0,
            "baseline": {"detected": 0, "assessed": 0, "rate": None},
            "combined": {"detected": 0, "assessed": 0, "rate": None},
            "valid_generated_tests": 0,
            "invalid_generated_tests": 0,
            "false_positives_on_reference": 0,
            "generated_tests_unassessed": 0,
            "model_tokens": {},
            "scenarios": [
                {
                    "scenario": run.scenario.id,
                    "run_id": str(run.run_id),
                    "baseline_detected": False,
                    "baseline_assessed": False,
                    "combined_detected": False,
                    "combined_assessed": False,
                    "duration_seconds": 0,
                    "execution": {},
                    "gate": decision,
                }
            ],
        }
        benchmark = directory / "benchmark.json"
        benchmark.write_text(json.dumps(fields), encoding="utf-8")
        assert (await client.get("/api/v1/evaluations")).json()[0]["mode"] == "replay"
        saved = await client.get("/api/v1/evaluations/replay/payment-1")
        assert saved.status_code == 200
        assert saved.json()["gate"] == decision

        fields["scenarios"][0]["run_id"] = "stale"
        benchmark.write_text(json.dumps(fields), encoding="utf-8")
        assert (await client.get("/api/v1/evaluations/replay/payment-1")).status_code == 503
