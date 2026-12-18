import json

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.api import analyses
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.schemas.execution import TestCaseResult as CaseResult
from backend.app.schemas.execution import TestExecutionResult as ExecutionResult
from backend.app.schemas.repository import RepositoryContext, SourceExcerpt
from backend.app.workflow.contracts import (
    SCENARIOS,
    Analysis,
    GeneratedSuite,
    Investigation,
    RiskPlan,
)
from backend.app.workflow.graph import analyse
from backend.app.workflow.model import ModelReply

SOURCE = """def test_transfer(payments):
    source = payments.wallet("USD", "1.00")
    dest = payments.wallet("USD", "0.00")
    result = payments.pay(source, dest, "USD", "1.00", "synthetic")
    assert result["status_code"] == 201
    assert payments.balance(source) == "0.00"
"""


def retrieve(*args) -> RepositoryContext:
    return RepositoryContext(
        target="payment-api",
        base_revision="base",
        candidate_revision="candidate",
        diff="+transfer",
        changed_files=[],
        baseline_tests=[],
        source=[
            SourceExcerpt(
                path="ledger.py",
                revision="candidate",
                start_line=10,
                end_line=10,
                text="def transfer(): ...",
            )
        ],
        requirements=SourceExcerpt(
            path="requirements.md",
            revision="candidate",
            start_line=4,
            end_line=4,
            text="- A transfer debits and credits the same amount.",
        ),
    )


class Model:
    name = "mock"

    def __init__(self, sources=None, classification="inconclusive"):
        self.sources = iter(sources or [SOURCE])
        self.classification = classification
        self.payloads = []

    def generate(self, instruction, payload, schema):
        self.payloads.append((schema, payload))
        if schema is RiskPlan:
            data = {
                "change_summary": "Transfer changed",
                "affected_functions": ["transfer"],
                "scenarios": [
                    {
                        "test_name": "test_transfer",
                        "regression_risk": "Wrong debit",
                        "severity": "high",
                        "missing_scenario": "Pay exact balance",
                        "expected_behaviour": "Source balance reaches zero",
                        "requirement_line": 4,
                        "supporting_source": {"path": "ledger.py", "line": 10},
                    }
                ],
            }
        elif schema is GeneratedSuite:
            data = {"source": next(self.sources)}
        else:
            assert schema is Investigation
            data = {
                "classification": self.classification,
                "summary": "Review transfer outcome",
                "likely_root_cause": "Possible change in validation",
                "uncertainty": "Single case",
                "evidence_ids": ["generated.candidate"],
                "source_locations": [{"path": "ledger.py", "line": 10}],
                "corrective_action": "Review the cited check.",
            }
        return ModelReply(content=json.dumps(data), input_tokens=3, output_tokens=4, total_tokens=7)


def result(status, revision=None):
    runtime_error = status == "runtime_failure"
    if runtime_error:
        status = "failed"
    if status == "collection_error":
        return ExecutionResult(
            status=status, revision=revision, errors=1, collection_errors=["fixture unavailable"]
        )
    if status == "infrastructure_error":
        return ExecutionResult(
            status=status, revision=revision, infrastructure_errors=["Docker unavailable"]
        )
    return ExecutionResult(
        status=status,
        revision=revision,
        total=1,
        passed=int(status == "passed"),
        failed=int(status == "failed"),
        tests=[
            CaseResult(
                name="test_transfer",
                class_name="generated",
                status=status,
                duration_seconds=0.1,
                assertion_failure=status == "failed" and not runtime_error,
            )
        ],
    )


def run(model, statuses):
    executions = []
    stages = []
    statuses = iter(statuses)

    def execute(target, revision, code=None):
        executions.append((revision, code))
        return result(next(statuses), revision)

    state = analyse(
        Analysis(scenario=SCENARIOS["payment-1"]),
        model,
        lambda r: stages.append(r.stage),
        retrieve=retrieve,
        execute=execute,
    )
    return state, executions, stages


def test_differential_failure_investigated_without_regeneration():
    state, executions, stages = run(
        Model(classification="likely_application_defect"), ["passed", "passed", "passed", "failed"]
    )
    assert state.status == "completed" and state.report.outcome == "regression_observed"
    assert state.investigation.classification == "likely_application_defect"
    assert executions[-2][1] == executions[-1][1] == state.attempts[0].executable_source
    assert len(state.attempts) == 1 and len(state.report.failing_tests) == 1
    assert {c.stage for c in state.calls} == {"planning", "generation", "investigation"}
    assert all(c.total_tokens == 7 and c.latency_ms >= 0 for c in state.calls)
    assert stages[-1] == "report"


def test_clean_run_skips_investigation_and_repairs_syntax_once():
    state, executions, _ = run(Model(["def (", SOURCE]), ["passed"] * 4)
    assert state.report.outcome == "checks_passed" and state.investigation is None
    assert state.attempts[0].syntax_error and len(executions) == 4


def test_second_syntax_error_stops_before_execution():
    state, executions, _ = run(Model(["def (", "def ("]), [])
    assert state.status == "error" and state.report.outcome == "inconclusive"
    assert len(state.attempts) == 2 and executions == []


def test_collection_error_reuses_baselines_and_retries_once():
    model = Model([SOURCE, SOURCE], "likely_invalid_generated_test")
    state, executions, _ = run(
        model,
        [
            "passed",
            "passed",
            "collection_error",
            "collection_error",
            "collection_error",
            "collection_error",
        ],
    )
    assert len(executions) == 6 and len(state.attempts) == 2
    assert model.payloads[-2][1]["repair"]["collection_errors"]
    assert state.report.outcome == "inconclusive"
    assert state.investigation.classification == "likely_invalid_generated_test"


def test_infrastructure_cannot_be_classified_as_application_defect():
    state, _, _ = run(
        Model(classification="likely_application_defect"), ["infrastructure_error"] * 4
    )
    assert state.status == "error" and state.investigation is None
    assert state.report.outcome == "inconclusive" and len(state.attempts) == 1


def test_candidate_runtime_failure_is_not_a_verified_regression():
    model = Model(classification="likely_application_defect")
    state, _, _ = run(model, ["passed", "passed", "passed", "runtime_failure"])
    assert model.payloads[-1][1]["paired_failures"] == []
    assert state.investigation is None
    assert state.report.outcome == "inconclusive"
    assert state.report.failing_tests == []
    assert len(state.attempts) == 1


def test_provider_failure_is_redacted_and_reported():
    model = Model()

    def unavailable(*args):
        raise RuntimeError("mock-sensitive-value")

    model.generate = unavailable
    state, _, _ = run(model, [])
    assert state.errors == ["planning: RuntimeError"]
    assert "mock-sensitive-value" not in state.model_dump_json()
    assert state.status == "error" and state.report.attempts == 0


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_api_schedules_persists_and_reopens_report(tmp_path, monkeypatch):
    model = Model()

    def workflow(initial, model, save, *, execute):
        return analyse(
            initial,
            model,
            save,
            retrieve=retrieve,
            execute=lambda _target, revision, _code=None: result("passed", revision),
        )

    monkeypatch.setattr(analyses, "analyse", workflow)
    settings = Settings(_env_file=None, runner="docker", access_code=None)
    app = create_app(settings, model=model, reports_dir=tmp_path)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        scenarios = (await client.get("/api/v1/scenarios")).json()
        assert {s["id"] for s in scenarios} == set(SCENARIOS)
        assert (
            await client.post("/api/v1/analyses", json={"scenario_id": "../other"})
        ).status_code == 422
        accepted = await client.post("/api/v1/analyses", json={"scenario_id": "payment-1"})
        assert accepted.status_code == 202 and accepted.json()["status"] == "queued"
    run_id = accepted.json()["run_id"]
    async with AsyncClient(
        transport=ASGITransport(app=create_app(settings, model=model, reports_dir=tmp_path)),
        base_url="http://test",
    ) as client:
        saved = await client.get(f"/api/v1/analyses/{run_id}")
        assert saved.status_code == 200
        assert saved.json()["report"]["outcome"] == "checks_passed"
        missing = await client.get("/api/v1/analyses/00000000-0000-0000-0000-000000000000")
        assert missing.status_code == 404


def test_collection_repair_cannot_drop_a_previous_assertion():
    repaired = SOURCE.replace('    assert result["status_code"] == 201\n', "")
    state, executions, _ = run(
        Model([SOURCE, repaired]), ["passed", "passed", "collection_error", "collection_error"]
    )
    assert len(executions) == 4 and state.status == "error"
    assert (
        state.attempts[1].validation_error
        == "Collection repair changed or removed a prior assertion."
    )


def test_failed_reference_is_inconclusive_without_regeneration():
    state, executions, _ = run(
        Model(classification="likely_invalid_generated_test"),
        ["passed", "passed", "failed", "failed"],
    )
    assert state.investigation.classification == "likely_invalid_generated_test"
    assert state.report.outcome == "inconclusive" and len(executions) == 4


def test_malformed_model_response_produces_terminal_report():
    model = Model()
    model.generate = lambda *args: ModelReply(content='{"unexpected": true}')
    state, executions, _ = run(model, [])
    assert state.status == "error" and not executions
    assert state.errors == ["planning: structured response failed schema validation"]
    assert state.report.outcome == "inconclusive"
