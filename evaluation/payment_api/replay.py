"""Trusted deterministic suites and a model double for offline benchmark runs."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from backend.app.qa.artifacts import (
    LOG_LIMIT,
    REPORT_LIMIT,
    RunArtifacts,
    parse_execution_artifacts,
)
from backend.app.qa.repository import BASELINE, SOURCE, RepositoryError, read_snapshot
from backend.app.qa.runner import GENERATED_PATH
from backend.app.schemas.execution import TestExecutionResult
from backend.app.workflow.contracts import GeneratedSuite, Investigation, RiskPlan
from backend.app.workflow.model import ModelReply
from backend.app.workflow.validation import FIXTURE

CASES = {
    "payment-1": (
        "Idempotency-Key",
        """def test_replayed_payment(payments):
    sender = payments.wallet("USD", "20.00")
    receiver = payments.wallet("USD", "0.00")
    first = payments.pay(sender, receiver, "USD", "2.25", "replay")
    second = payments.pay(sender, receiver, "USD", "2.25", "replay")
    assert first["status_code"] == 201
    assert second["id"] == first["id"]
    assert payments.balance(sender) == "17.75"
""",
    ),
    "payment-2": (
        "insufficient funds",
        """def test_excess_debit(payments):
    sender = payments.wallet("USD", "4.00")
    receiver = payments.wallet("USD", "0.00")
    excess = payments.pay(sender, receiver, "USD", "4.01", "excess")
    assert excess["status_code"] == 409
    assert payments.balance(sender) == "4.00"
""",
    ),
    "payment-3": (
        "excess precision",
        """def test_fractional_precision(payments):
    sender = payments.wallet("USDC", "2.000000")
    receiver = payments.wallet("USDC", "0.000000")
    precise = payments.pay(sender, receiver, "USDC", "0.5000001", "precision")
    assert precise["status_code"] == 422
    assert payments.balance(sender) == "2.000000"
""",
    ),
}


class ReplayModel:
    name = "deterministic-replay"

    def __init__(self, scenario_id: str):
        self.keyword, self.source = CASES[scenario_id]

    def generate(self, instruction, payload, schema) -> ModelReply:
        if schema is RiskPlan:
            context = payload["context"]
            requirements = context["requirements"]
            source = next(iter(context["source"]), requirements)
            line = next(
                requirements["start_line"] + offset
                for offset, text in enumerate(requirements["text"].splitlines())
                if self.keyword in text
            )
            value = RiskPlan.model_validate(
                {
                    "change_summary": "Deterministic payment regression fixture.",
                    "affected_functions": ["transfer"],
                    "scenarios": [
                        {
                            "test_name": self.source.split("(")[0].removeprefix("def "),
                            "regression_risk": "A payment invariant may be violated.",
                            "severity": "high",
                            "missing_scenario": "Exercise the selected payment requirement.",
                            "expected_behaviour": requirements["text"].splitlines()[
                                line - requirements["start_line"]
                            ],
                            "requirement_line": line,
                            "supporting_source": {
                                "path": source["path"],
                                "line": source["start_line"],
                            },
                        }
                    ],
                }
            )
        elif schema is GeneratedSuite:
            value = GeneratedSuite(source=self.source)
        else:
            value = Investigation(
                classification="inconclusive",
                summary="Replay investigation stub. Use the paired execution evidence.",
                likely_root_cause="The reference and candidate may handle the request differently.",
                evidence_ids=["generated.candidate"],
                source_locations=[],
                corrective_action="Review the candidate assertion and recorded requests.",
                uncertainty="This replay uses deterministic responses without model inference.",
            )
        return ModelReply(content=value.model_dump_json())


class ReplayExecutor:
    """Execute only the selected checked-in suite and the pinned fixture commits."""

    def __init__(
        self, revisions: set[str], model: ReplayModel, snapshots: dict[str, dict[str, str]]
    ):
        self.revisions = revisions
        self.snapshots = snapshots
        self.code = FIXTURE.read_text(encoding="utf-8") + "\n\n" + model.source

    def __call__(self, target, revision, generated_source=None) -> TestExecutionResult:
        if target != "payment-api" or revision not in self.revisions:
            raise ValueError("Replay requires a pinned payment fixture.")
        if generated_source is not None and generated_source != self.code:
            raise ValueError("Host replay accepts only the checked-in deterministic test code.")
        started = monotonic()
        try:
            with TemporaryDirectory(prefix="testpilot-replay-") as directory:
                result = self._run(Path(directory), target, revision, generated_source is not None)
        except (OSError, RepositoryError, subprocess.TimeoutExpired):
            result = TestExecutionResult(
                status="infrastructure_error",
                infrastructure_errors=["Trusted replay failed to start or timed out."],
            )
        result.duration_seconds = monotonic() - started
        result.revision = revision
        return result

    def _run(self, root: Path, target, revision: str, generated: bool) -> TestExecutionResult:
        if revision not in self.snapshots:
            self.snapshots[revision] = read_snapshot(target, revision)
        snapshot = self.snapshots[revision]
        tests = [GENERATED_PATH] if generated else list(BASELINE)
        files = {path: snapshot[path] for path in SOURCE}
        files.update(
            {GENERATED_PATH: self.code} if generated else {path: snapshot[path] for path in tests}
        )
        for name, text in files.items():
            file = root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        junit, coverage = root / "junit.xml", root / "coverage.json"
        env = {
            key: value
            for key, value in os.environ.items()
            if "GEMINI" not in key.upper()
            and key not in {"GOOGLE_API_KEY", "PYTEST_ADDOPTS", "PYTHONPATH"}
        }
        env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", COVERAGE_FILE=str(root / ".coverage"))
        test = subprocess.run(
            [
                sys.executable,
                "-m",
                "coverage",
                "run",
                "--source=demo_apps.payment_api.app",
                "-m",
                "pytest",
                "-p",
                "anyio.pytest_plugin",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "--junitxml",
                str(junit),
                "-o",
                "junit_logging=system-out",
                "--basetemp",
                str(root / "tmp"),
                "--",
                *tests,
            ],
            cwd=root,
            env=env,
            capture_output=True,
            timeout=45,
            check=False,
        )
        measured = subprocess.run(
            [sys.executable, "-m", "coverage", "json", "-o", str(coverage)],
            cwd=root,
            env=env,
            capture_output=True,
            timeout=10,
            check=False,
        )
        return parse_execution_artifacts(
            RunArtifacts(
                exit_code=test.returncode if 0 <= test.returncode <= 255 else 255,
                stdout=test.stdout[:LOG_LIMIT].decode(errors="replace"),
                stderr=test.stderr[:LOG_LIMIT].decode(errors="replace"),
                junit=junit.read_text(encoding="utf-8")
                if junit.exists() and junit.stat().st_size <= REPORT_LIMIT
                else None,
                coverage=coverage.read_text(encoding="utf-8")
                if measured.returncode == 0 and coverage.stat().st_size <= REPORT_LIMIT
                else None,
            )
        )
