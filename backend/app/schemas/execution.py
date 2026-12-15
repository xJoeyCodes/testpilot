from typing import Literal

from pydantic import BaseModel, Field

ExecutionStatus = Literal[
    "passed",
    "failed",
    "collection_error",
    "test_error",
    "infrastructure_error",
    "timeout",
    "invalid_input",
    "no_tests",
]


class PaymentObservation(BaseModel):
    source: str
    destination: str
    currency: str
    amount: str
    key: str
    status_code: int
    payment_id: str | None
    balance_before: str | None
    balance_after: str | None


class TestCaseResult(BaseModel):
    name: str
    class_name: str
    status: Literal["passed", "failed", "skipped", "error"]
    duration_seconds: float = Field(ge=0, allow_inf_nan=False)
    message: str | None = None
    detail: str | None = None
    assertion_failure: bool = False
    payments: list[PaymentObservation] = Field(default_factory=list)


class CoverageResult(BaseModel):
    percent_covered: float = Field(ge=0, le=100, allow_inf_nan=False)
    covered_lines: int = Field(ge=0)
    total_lines: int = Field(ge=0)


class TestExecutionResult(BaseModel):
    status: ExecutionStatus
    revision: str | None = None
    duration_seconds: float = 0.0
    exit_code: int | None = None
    docker_exit_code: int | None = None
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    tests: list[TestCaseResult] = Field(default_factory=list)
    collection_errors: list[str] = Field(default_factory=list)
    infrastructure_errors: list[str] = Field(default_factory=list)
    coverage: CoverageResult | None = None
    stdout: str = ""
    stderr: str = ""
