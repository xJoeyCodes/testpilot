import json
import subprocess
from pathlib import Path

import pytest

from backend.app.qa import runner
from backend.app.qa.artifacts import RunArtifacts, parse_execution_artifacts
from backend.app.qa.repository import BASELINE, SOURCE

PASSING = '<testsuite><testcase classname="baseline" name="test_health" time="0.01"/></testsuite>'
MIXED = """<testsuites><testsuite>
<testcase classname="checks" name="test_ok" time="0.04"/>
<testcase classname="checks" name="test_transfer" time="0.02">
  <failure message="assert 14 == 17">wallet was debited twice</failure>
</testcase>
<testcase classname="checks" name="test_optional"><skipped message="optional"/></testcase>
</testsuite></testsuites>"""
ERROR = """<testsuite><testcase classname="checks" name="test_import">
<error message="could not import test module">ImportError</error>
</testcase></testsuite>"""


def test_reports_preserve_counts_assertions_and_coverage() -> None:
    artifacts = RunArtifacts(
        exit_code=1,
        stdout="run log",
        stderr="",
        junit=MIXED,
        coverage=json.dumps(
            {
                "totals": {
                    "percent_covered": 75.0,
                    "covered_lines": 3,
                    "num_statements": 4,
                }
            }
        ),
    )
    result = parse_execution_artifacts(artifacts)
    assert result.status == "failed"
    assert (result.total, result.passed, result.failed, result.skipped, result.errors) == (
        3,
        1,
        1,
        1,
        0,
    )
    assert result.tests[1].message == "assert 14 == 17"
    assert result.tests[1].detail == "wallet was debited twice"
    assert result.coverage is not None and result.coverage.percent_covered == 75.0


@pytest.mark.parametrize(
    ("code", "xml", "status"),
    [
        (2, ERROR, "collection_error"),
        (1, ERROR, "test_error"),
        (1, None, "infrastructure_error"),
        (1, "<invalid>", "infrastructure_error"),
        (2, PASSING, "infrastructure_error"),
        (5, "<testsuite/>", "no_tests"),
    ],
)
def test_report_errors_are_separate_from_defects(code: int, xml: str | None, status: str) -> None:
    result = parse_execution_artifacts(
        RunArtifacts(exit_code=code, stdout="", stderr="", junit=xml)
    )
    assert result.status == status
    assert result.failed == 0
    if status == "collection_error":
        assert result.collection_errors == ["could not import test module"]


def test_command_uses_only_the_disposable_readonly_mount(tmp_path: Path) -> None:
    workspace = tmp_path / "fixture with spaces"
    args = runner.build_run_command(workspace, "testpilot-unit", generated=True)

    assert args.count("--mount") == 1
    assert f"type=bind,source={workspace},target=/workspace,readonly" in args
    assert {
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65532:65532",
        "--memory=384m",
        "--memory-swap=384m",
        "--cpus=1",
        "--pids-limit=64",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--rm",
    } <= set(args)
    assert args[-2:] == [runner.IMAGE, runner.GENERATED_PATH]
    assert "--env" not in args
    assert runner.build_run_command(workspace, "testpilot-unit", generated=False)[-1] == BASELINE[0]


def test_runner_copies_only_source_and_generated_test_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = None
    generated_source = "raise RuntimeError('container only')\n"

    def docker(args: list[str], timeout: int) -> subprocess.CompletedProcess:
        nonlocal workspace
        mount = args[args.index("--mount") + 1]
        workspace = Path(
            mount.removeprefix("type=bind,source=").removesuffix(",target=/workspace,readonly")
        )
        expected = {*SOURCE, runner.GENERATED_PATH}
        assert {
            p.relative_to(workspace).as_posix() for p in workspace.rglob("*") if p.is_file()
        } == expected
        assert (workspace / runner.GENERATED_PATH).read_text() == generated_source
        assert timeout == runner.TIMEOUT_SECONDS
        envelope = RunArtifacts(exit_code=0, stdout="result", stderr="", junit=PASSING)
        return subprocess.CompletedProcess(args, 0, envelope.model_dump_json().encode(), b"")

    monkeypatch.setattr(runner, "_docker_process", docker)

    result = runner.run_payment_tests("payment-api", "HEAD", generated_source)
    assert result.status == "passed" and result.passed == 1 and result.revision
    assert workspace is not None and not workspace.exists()


def test_invalid_generated_syntax_never_starts_docker(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object) -> None:
        pytest.fail(f"Docker unexpectedly invoked: {args}")

    monkeypatch.setattr(runner, "_docker_process", unexpected)
    assert runner.run_payment_tests("payment-api", "HEAD", "return 5").status == "invalid_input"
    assert runner.run_payment_tests("unknown", "HEAD").status == "invalid_input"


def test_timeout_requests_container_cleanup(monkeypatch: pytest.MonkeyPatch) -> None:
    invocations = []

    def docker(args: list[str], timeout: int) -> subprocess.CompletedProcess:
        invocations.append(args)
        if "run" in args:
            raise subprocess.TimeoutExpired(args, timeout, output=b"partial output")
        return subprocess.CompletedProcess(args, 0, b"", b"")

    monkeypatch.setattr(runner, "_docker_process", docker)
    result = runner.run_payment_tests("payment-api", "HEAD")

    assert result.status == "timeout" and result.stdout == "partial output"
    assert invocations[1][-3:] == [
        "rm",
        "--force",
        invocations[0][invocations[0].index("--name") + 1],
    ]


def test_unavailable_docker_is_reported_without_host_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_docker(*args: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(runner, "_docker_process", no_docker)
    result = runner.run_payment_tests("payment-api", "HEAD", "raise RuntimeError('container only')")
    assert result.status == "infrastructure_error"
    assert result.infrastructure_errors == ["Docker CLI is not installed"]
    assert result.total == 0
