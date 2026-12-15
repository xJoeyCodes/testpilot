from unittest.mock import Mock, patch

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.workflow.contracts import GeneratedSuite, PlannedCase, Reference, RiskPlan
from backend.app.workflow.model import GeminiClient, WorkflowError
from backend.app.workflow.validation import validate_suite


def plan() -> RiskPlan:
    return RiskPlan(
        change_summary="Changed transfer handling",
        affected_functions=["transfer"],
        scenarios=[
            PlannedCase(
                test_name="test_transfer",
                regression_risk="Wrong debit",
                severity="high",
                missing_scenario="Exact balance",
                expected_behaviour="Zero balance",
                requirement_line=5,
                supporting_source=Reference(path="ledger.py", line=1),
            )
        ],
    )


def test_gemini_structured_request_and_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "local-test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "mock-model")
    adapter = GeminiClient(Settings(_env_file=None))
    with patch("backend.app.workflow.model.genai.Client") as client:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value = Mock(
            text='{"source":"example"}',
            usage_metadata=Mock(
                prompt_token_count=4, candidates_token_count=2, total_token_count=6
            ),
        )
        reply = adapter.generate("Generate tests.", {"context": "fixture"}, GeneratedSuite)
    assert adapter.name == "mock-model"
    assert (
        generate.call_args.kwargs["config"].response_json_schema
        == GeneratedSuite.model_json_schema()
    )
    assert GeneratedSuite.model_validate_json(reply.content).source == "example"
    assert reply.total_tokens == 6


def test_rejects_malformed_structured_plan() -> None:
    raw = plan().model_dump()
    raw["scenarios"][0]["severity"] = "maybe"
    with pytest.raises(ValidationError):
        RiskPlan.model_validate(raw)


@pytest.mark.parametrize(
    "body",
    [
        'result = payments.pay("a","b","USD","1","k")\n    assert result["status_code"] == 201',
        "import os",
        "assert 1 == 1",
        'assert payments.balance("a") == "1.00"\n    result = payments.pay("a","b","USD","1","k")',
    ],
)
def test_validation_requires_payment_and_post_transfer_balance(body: str) -> None:
    with pytest.raises(WorkflowError):
        validate_suite("def test_transfer(payments):\n    " + body, plan())
