import json

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import create_app
from backend.app.workflow.contracts import SCENARIOS, Analysis


@pytest.fixture
def anyio_backend():
    return "asyncio"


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
