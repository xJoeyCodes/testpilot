from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from backend.app.schemas.execution import TestExecutionResult
from backend.app.schemas.repository import RepositoryContext

Text = Annotated[str, Field(min_length=1, max_length=2000)]
Stage = Literal[
    "queued",
    "context",
    "planning",
    "generation",
    "validation",
    "execution",
    "investigation",
    "report",
]


class Reference(BaseModel):
    path: Text
    line: int = Field(ge=1)


class PlannedCase(BaseModel):
    test_name: str = Field(pattern=r"^test_[a-z][a-z0-9_]{0,80}$")
    regression_risk: Text
    severity: Literal["low", "medium", "high", "critical"]
    missing_scenario: Text
    expected_behaviour: Text
    requirement_line: int = Field(ge=1)
    supporting_source: Reference


class RiskPlan(BaseModel):
    change_summary: Text
    affected_functions: list[Text]
    scenarios: list[PlannedCase] = Field(min_length=1, max_length=5)


class GeneratedSuite(BaseModel):
    source: str = Field(min_length=1, max_length=20000)


class Investigation(BaseModel):
    classification: Literal[
        "likely_application_defect",
        "likely_invalid_generated_test",
        "environment_or_dependency_failure",
        "inconclusive",
    ]
    summary: Text
    likely_root_cause: Text
    evidence_ids: list[Text] = Field(min_length=1)
    source_locations: list[Reference]
    corrective_action: Text
    uncertainty: Text


class ModelCall(BaseModel):
    status: Literal["completed", "error"] = "error"
    stage: Stage
    model: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class Attempt(BaseModel):
    source: str
    executable_source: str | None = None
    validation_error: str | None = None
    syntax_error: bool = False
    candidate: TestExecutionResult | None = None
    reference: TestExecutionResult | None = None


class Report(BaseModel):
    outcome: Literal["regression_observed", "checks_passed", "inconclusive"]
    reason: str
    failing_tests: list[str]
    attempts: int


class Scenario(BaseModel):
    id: str
    target: Literal["payment-api"] = "payment-api"
    reference: str
    candidate: str


REFERENCE = "522dc4af96fccac8614ddf306265fc872518b9c0"
SCENARIOS = {
    f"payment-{i}": Scenario(
        id=f"payment-{i}", reference=REFERENCE, candidate=f"refs/testpilot/payment-{i}"
    )
    for i in range(1, 4)
}


class StageTrace(BaseModel):
    stage: Stage
    status: Literal["completed", "error"]
    duration_ms: int = Field(ge=0)
    errors: list[str] = Field(default_factory=list)


class Analysis(BaseModel):
    run_id: UUID = Field(default_factory=uuid4)
    scenario: Scenario
    origin: Literal["live", "replay", "unspecified"] = "unspecified"
    stage: Stage = "queued"
    status: Literal["queued", "running", "completed", "error"] = "queued"
    context: RepositoryContext | None = None
    plan: RiskPlan | None = None
    attempts: list[Attempt] = Field(default_factory=list)
    baseline_candidate: TestExecutionResult | None = None
    baseline_reference: TestExecutionResult | None = None
    investigation: Investigation | None = None
    traces: list[StageTrace] = Field(default_factory=list)
    calls: list[ModelCall] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    report: Report | None = None
