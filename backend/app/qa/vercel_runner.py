from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from pydantic import ValidationError
from vercel.sandbox import (
    NetworkPolicy,
    SandboxError,
    SandboxResources,
    SandboxTimeoutError,
    SnapshotSource,
    sync,
)

from backend.app.schemas.execution import TestExecutionResult

from .artifacts import RunArtifacts, parse_execution_artifacts
from .repository import BASELINE, DemoTarget, RepositoryError, read_snapshot, resolve_revision
from .runner import GENERATED_PATH, TIMEOUT_SECONDS, select_test_files

DRIVER = Path(__file__).resolve().parents[3] / "docker/payment-runner/driver.py"
REMOTE_DRIVER = "testpilot_driver.py"


@dataclass(frozen=True)
class VercelRunner:
    snapshot_id: str

    def __call__(
        self, target: DemoTarget, revision: str, generated_source: str | None = None
    ) -> TestExecutionResult:
        started = monotonic()
        commit = None
        try:
            commit = resolve_revision(target, revision)
            files = select_test_files(read_snapshot(target, commit), generated_source)
        except (RepositoryError, SyntaxError, UnicodeError, ValueError):
            result = TestExecutionResult(
                status="invalid_input",
                infrastructure_errors=["The approved payment files or test source are invalid."],
            )
        else:
            result = self._execute(files, generated_source is not None)
        result.revision = commit
        result.duration_seconds = monotonic() - started
        return result

    def _execute(self, files: dict[str, str], generated: bool) -> TestExecutionResult:
        if not self.snapshot_id:
            return TestExecutionResult(
                status="infrastructure_error",
                infrastructure_errors=["Set TESTPILOT_RUNNER_SNAPSHOT_ID for Vercel execution."],
            )
        try:
            with sync.create_sandbox(
                source=SnapshotSource(snapshot_id=self.snapshot_id),
                persistent=False,
                execution_time_limit=90,
                resources=SandboxResources(vcpus=1),
                network_policy=NetworkPolicy.deny_all(),
            ) as sandbox:
                with sandbox.fs.batch() as batch:
                    batch.write_bytes(REMOTE_DRIVER, DRIVER.read_bytes(), mode=0o444)
                    for path, source in files.items():
                        batch.write_bytes(path, source.encode("utf-8"), mode=0o444)
                paths = [GENERATED_PATH] if generated else list(BASELINE)
                command = sandbox.run_command(
                    "./.venv/bin/python",
                    [REMOTE_DRIVER, *paths],
                    env={"PYTHONDONTWRITEBYTECODE": "1"},
                    kill_after=TIMEOUT_SECONDS,
                    capture_output=True,
                )
                if command.returncode in {-9, -15, 124, 137, 143}:
                    return TestExecutionResult(
                        status="timeout",
                        infrastructure_errors=["The managed test command was terminated."],
                    )
                if command.returncode != 0:
                    raise ValueError("test driver failed")
                output = command.stdout or b""
                if len(output) > 4_000_000:
                    raise ValueError("artifact envelope exceeds size limit")
                return parse_execution_artifacts(RunArtifacts.model_validate_json(output))
        except SandboxTimeoutError:
            return TestExecutionResult(
                status="timeout", infrastructure_errors=["The Vercel Sandbox timed out."]
            )
        except (SandboxError, OSError, ValidationError, ValueError):
            return TestExecutionResult(
                status="infrastructure_error",
                infrastructure_errors=["Vercel Sandbox did not return usable test artifacts."],
            )
