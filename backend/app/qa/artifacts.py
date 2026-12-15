import json
import re
from collections import Counter
from xml.etree import ElementTree

from pydantic import BaseModel, Field, ValidationError

from backend.app.schemas.execution import (
    CoverageResult,
    ExecutionStatus,
    PaymentObservation,
    TestCaseResult,
    TestExecutionResult,
)

REPORT_LIMIT = 256_000
LOG_LIMIT = 32_000


class RunArtifacts(BaseModel):
    exit_code: int = Field(ge=0, le=255)
    stdout: str = Field(max_length=LOG_LIMIT)
    stderr: str = Field(max_length=LOG_LIMIT)
    junit: str | None = Field(default=None, max_length=REPORT_LIMIT)
    coverage: str | None = Field(default=None, max_length=REPORT_LIMIT)


def _payment_observations(case: ElementTree.Element) -> list[PaymentObservation]:
    observations = []
    for line in (case.findtext("system-out") or "").splitlines():
        if line.startswith("TESTPILOT_PAYMENT "):
            try:
                observation = PaymentObservation.model_validate_json(
                    line.removeprefix("TESTPILOT_PAYMENT ")
                )
            except ValidationError:
                continue
            observations.append(observation)
    return observations


def is_assertion_failure(message: str | None, detail: str | None) -> bool:
    return bool(
        (message or "").startswith(("AssertionError", "assert "))
        or re.search(r"(?m)(?:^|^E\s+|:\d+:\s*)AssertionError\b|^E\s+assert\b", detail or "")
    )


def _junit_tests(document: str) -> list[TestCaseResult]:
    if "<!DOCTYPE" in document.upper():
        raise ValueError("JUnit document may not contain a doctype")
    root = ElementTree.fromstring(document)
    if root.tag not in {"testsuites", "testsuite"}:
        raise ValueError("unrecognised JUnit document")
    cases = []
    for case in root.iter("testcase"):
        status = "passed"
        message = detail = None
        for tag, outcome in (("error", "error"), ("failure", "failed"), ("skipped", "skipped")):
            node = case.find(tag)
            if node is not None:
                status = outcome
                message = node.get("message", "")[:2_000] or None
                detail = (node.text or "")[:4_000] or None
                break
        cases.append(
            TestCaseResult(
                name=case.attrib["name"][:300],
                class_name=case.get("classname", "")[:300],
                status=status,
                duration_seconds=float(case.get("time", "0")),
                message=message,
                detail=detail,
                assertion_failure=status == "failed" and is_assertion_failure(message, detail),
                payments=_payment_observations(case),
            )
        )
    return cases


def _coverage(document: str | None) -> CoverageResult | None:
    if not document:
        return None
    try:
        totals = json.loads(document)["totals"]
        return CoverageResult(
            percent_covered=totals["percent_covered"],
            covered_lines=totals["covered_lines"],
            total_lines=totals["num_statements"],
        )
    except (ValueError, KeyError, TypeError):
        return None


def parse_execution_artifacts(artifacts: RunArtifacts) -> TestExecutionResult:
    common = {
        "exit_code": artifacts.exit_code,
        "stdout": artifacts.stdout,
        "stderr": artifacts.stderr,
        "coverage": _coverage(artifacts.coverage),
    }
    if artifacts.exit_code not in {0, 1, 2, 5} or artifacts.junit is None:
        return TestExecutionResult(
            status="infrastructure_error",
            infrastructure_errors=["Pytest did not produce a usable JUnit report or exit code"],
            **common,
        )
    try:
        tests = _junit_tests(artifacts.junit)
    except (ElementTree.ParseError, ValueError, KeyError, ValidationError):
        return TestExecutionResult(
            status="infrastructure_error",
            infrastructure_errors=["Invalid JUnit report"],
            **common,
        )

    counts = Counter(test.status for test in tests)
    status: ExecutionStatus
    collection_errors = []
    infrastructure_errors = []
    match artifacts.exit_code:
        case 2 if counts["error"]:
            status = "collection_error"
            collection_errors = [
                test.message or test.name for test in tests if test.status == "error"
            ]
        case 1 if counts["error"]:
            status = "test_error"
        case 1 if counts["failed"]:
            status = "failed"
        case 0 if tests and not counts["failed"] and not counts["error"]:
            status = "passed"
        case 5 if not tests:
            status = "no_tests"
        case _:
            status = "infrastructure_error"
            infrastructure_errors = [
                "Pytest exit code and JUnit results disagree or run was interrupted"
            ]
    return TestExecutionResult(
        status=status,
        total=len(tests),
        passed=counts["passed"],
        failed=counts["failed"],
        skipped=counts["skipped"],
        errors=counts["error"],
        tests=tests,
        collection_errors=collection_errors,
        infrastructure_errors=infrastructure_errors,
        **common,
    )
