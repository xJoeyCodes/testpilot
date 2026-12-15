from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel

from backend.app.qa.artifacts import is_assertion_failure
from backend.app.qa.repository import RepositoryError
from backend.app.schemas.execution import TestCaseResult, TestExecutionResult
from backend.app.workflow.contracts import Analysis, Attempt
from backend.app.workflow.model import WorkflowError
from backend.app.workflow.validation import validate_suite

Decision = Literal["PASS", "BLOCK", "REVIEW"]
EXIT_CODES: dict[Decision, int] = {"PASS": 0, "BLOCK": 1, "REVIEW": 2}


class QualityReport(BaseModel):
    run_id: str
    scenario: str
    origin: str
    decision: Decision
    reasons: list[str]
    verified_failures: list[str]


@dataclass
class Comparison:
    complete: bool = False
    verified: list[tuple[TestCaseResult, TestCaseResult]] = field(default_factory=list)
    reference_failures: int = 0
    valid: int = 0
    invalid: int = 0


def compare(
    run: Analysis,
    reference: TestExecutionResult | None,
    candidate: TestExecutionResult | None,
    expected: set[str] | None = None,
) -> Comparison:
    """Match case identities in complete assertion/pass runs for the recorded commit pair."""
    result = Comparison()
    if not run.context or not reference or reference.revision != run.context.base_revision:
        return result
    result.reference_failures = sum(case.status == "failed" for case in reference.tests)
    result.invalid = sum(case.status in {"failed", "error"} for case in reference.tests)
    if (
        not candidate
        or candidate.revision != run.context.candidate_revision
        or reference.status not in {"passed", "failed"}
        or candidate.status not in {"passed", "failed"}
    ):
        return result

    left = {(case.class_name, case.name): case for case in reference.tests}
    right = {(case.class_name, case.name): case for case in candidate.tests}
    if not left or len(left) != len(reference.tests) or len(right) != len(candidate.tests):
        return result
    if left.keys() != right.keys() or (
        expected is not None
        and ({case.name for case in left.values()} != expected or len(left) != len(expected))
    ):
        return result

    for key, base in left.items():
        changed = right[key]
        if base.status != "passed":
            continue
        assertion = changed.status == "failed" and (
            changed.assertion_failure or is_assertion_failure(changed.message, changed.detail)
        )
        if changed.status == "passed" or assertion:
            result.valid += 1
        elif changed.status == "failed":
            result.invalid += 1
        if assertion:
            result.verified.append((base, changed))
    result.complete = result.valid == len(left)
    return result


def compare_generated(run: Analysis, attempt: Attempt | None) -> Comparison:
    if not attempt or attempt.validation_error or not attempt.executable_source or not run.plan:
        return Comparison(invalid=len(run.plan.scenarios) if attempt and run.plan else 0)
    expected = {case.test_name for case in run.plan.scenarios}
    try:
        if validate_suite(attempt.source, run.plan) != attempt.executable_source:
            return Comparison(invalid=len(expected))
    except (SyntaxError, RepositoryError, WorkflowError):
        return Comparison(invalid=len(expected))
    result = compare(run, attempt.reference, attempt.candidate, expected)
    if any(
        outcome
        and outcome.status in {"collection_error", "test_error", "no_tests", "invalid_input"}
        for outcome in (attempt.reference, attempt.candidate)
    ):
        result.invalid = len(expected)
    return result


def quality_gate(run: Analysis) -> QualityReport:
    base = compare(run, run.baseline_reference, run.baseline_candidate)
    generated = compare_generated(run, run.attempts[-1] if run.attempts else None)
    failures = [
        f"{suite}: {case.class_name}::{case.name}"
        for suite, pair in (("baseline", base), ("generated", generated))
        for _, case in pair.verified
    ]
    if failures:
        decision, reasons = (
            "BLOCK",
            ["A matched test passed on the reference and failed a candidate assertion."],
        )
    elif run.status == "completed" and not run.errors and base.complete and generated.complete:
        decision, reasons = (
            "PASS",
            ["Both suites completed on both revisions without a verified regression."],
        )
    else:
        decision, reasons = (
            "REVIEW",
            ["The run has incomplete evidence, invalid tests or unresolved errors.", *run.errors],
        )
    return QualityReport(
        run_id=str(run.run_id),
        scenario=run.scenario.id,
        origin=run.origin,
        decision=decision,
        reasons=reasons,
        verified_failures=failures,
    )
