import pytest

from backend.app.qa.artifacts import RunArtifacts, parse_execution_artifacts
from backend.app.qa.gate import EXIT_CODES, quality_gate
from backend.tests.test_workflow import Model, run
from evaluation.payment_api.benchmark import measure


@pytest.mark.parametrize(
    ("status", "assertion", "revision", "expected"),
    [
        ("passed", False, "candidate", "PASS"),
        ("failed", True, "candidate", "BLOCK"),
        ("failed", False, "candidate", "REVIEW"),
        ("failed", True, "different", "REVIEW"),
        ("infrastructure_error", False, "candidate", "REVIEW"),
    ],
)
def test_quality_gate_uses_paired_execution_evidence(status, assertion, revision, expected):
    state, _, _ = run(Model(), ["passed", "passed", "passed", status])
    state.origin = "replay"
    state.baseline_reference.revision = "base"
    state.baseline_candidate.revision = "candidate"
    attempt = state.attempts[-1]
    attempt.reference.revision = "base"
    attempt.candidate.revision = revision
    if attempt.candidate.tests:
        attempt.candidate.tests[0].assertion_failure = assertion

    report = quality_gate(state)
    assert report.decision == expected and report.origin == "replay"
    assert EXIT_CODES[report.decision] == {"PASS": 0, "BLOCK": 1, "REVIEW": 2}[expected]


def test_invalid_reference_records_a_false_positive():
    state, _, _ = run(Model(), ["passed", "passed", "failed", "failed"])
    attempt = state.attempts[-1]
    attempt.reference.revision = "base"
    attempt.reference.tests[0].assertion_failure = True
    attempt.candidate.revision = "candidate"
    attempt.candidate.tests[0].assertion_failure = True
    row = measure(state, 1)
    assert row["false_positives_on_reference"] == 1
    assert row["invalid_generated_tests"] == 1
    assert not row["combined_detected"]
    assert row["gate"]["decision"] == "REVIEW"


def test_benchmark_does_not_count_unattributed_failure():
    state, _, _ = run(Model(), ["passed", "passed", "passed", "failed"])
    attempt = state.attempts[-1]
    attempt.reference.revision = "base"
    attempt.candidate.revision = "candidate"
    attempt.candidate.tests[0].assertion_failure = True
    assert quality_gate(state).decision == "BLOCK"
    row = measure(state, 1)
    assert row["valid_generated_tests"] == 1
    assert not row["combined_detected"]
    assert not row["combined_assessed"]
    assert row["gate"]["decision"] == "REVIEW"


def test_trace_keeps_each_syntax_attempt():
    state, _, _ = run(Model(["def (", "def ("]), [])
    traces = state.traces
    assert [trace.status for trace in traces if trace.stage == "validation"] == ["error", "error"]
    assert all(trace.duration_ms >= 0 for trace in traces)
    assert traces[-1].stage == "report"


@pytest.mark.parametrize(
    ("message", "assertion"),
    [
        ("assert 201 == 409", True),
        ("AssertionError: bad balance", True),
        ("TypeError: invalid response", False),
    ],
)
def test_junit_distinguishes_plain_assertions_from_runtime_errors(message, assertion):
    artifacts = RunArtifacts(
        exit_code=1,
        stdout="",
        stderr="",
        junit=(
            f'<testsuite><testcase name="test_pay"><failure message="{message}" />'
            "</testcase></testsuite>"
        ),
    )
    case = parse_execution_artifacts(artifacts).tests[0]
    assert case.assertion_failure is assertion
