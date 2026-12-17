import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from pydantic import ValidationError

from backend.app.schemas.execution import TestExecutionResult

from .artifacts import LOG_LIMIT, RunArtifacts, parse_execution_artifacts
from .repository import (
    BASELINE,
    MAX_BLOB_BYTES,
    SOURCE,
    DemoTarget,
    RepositoryError,
    check_content,
    read_snapshot,
    resolve_revision,
)

IMAGE = "testpilot-payment-runner:step3"
TIMEOUT_SECONDS = 45
GENERATED_PATH = "generated/test_generated.py"
_DOCKER_ENV = {
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "PATHEXT",
    "HOME",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "TEMP",
    "TMP",
    "LANG",
}


def _docker() -> list[str]:
    endpoint = (
        "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
    )
    return ["docker", "--host", endpoint]


def build_run_command(workspace: Path, name: str, *, generated: bool) -> list[str]:
    tests = [GENERATED_PATH] if generated else list(BASELINE)
    return [
        *_docker(),
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--user=65532:65532",
        "--read-only",
        "--cpus=1",
        "--memory=384m",
        "--memory-swap=384m",
        "--pids-limit=64",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777",
        "--ulimit",
        "fsize=2097152:2097152",
        "--log-driver=local",
        "--log-opt=max-size=1m",
        "--log-opt=max-file=2",
        "--mount",
        f"type=bind,source={workspace},target=/workspace,readonly",
        "--workdir",
        "/workspace",
        IMAGE,
        *tests,
    ]


def _docker_process(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if key.upper() in _DOCKER_ENV}
    return subprocess.run(args, env=env, check=False, capture_output=True, timeout=timeout)


def _remove_container(name: str) -> str | None:
    try:
        result = _docker_process([*_docker(), "rm", "--force", name], 10)
        if result.returncode and b"no such container" not in result.stderr.lower():
            return "could not confirm container cleanup"
    except (OSError, subprocess.TimeoutExpired):
        return "could not confirm container cleanup"
    return None


def _text(output: bytes | str | None) -> str:
    if isinstance(output, bytes):
        return output[:LOG_LIMIT].decode("utf-8", errors="replace")[:LOG_LIMIT]
    return (output or "")[:LOG_LIMIT]


def select_test_files(snapshot: dict[str, str], generated_source: str | None) -> dict[str, str]:
    test_paths = () if generated_source is not None else BASELINE
    if any(path not in snapshot for path in (*SOURCE, *test_paths)):
        raise RepositoryError("selected revision has an incomplete payment fixture")
    selected = {path: snapshot[path] for path in (*SOURCE, *test_paths)}
    if generated_source is not None:
        if len(generated_source.encode("utf-8")) > MAX_BLOB_BYTES:
            raise RepositoryError("generated test exceeds size limit")
        compile(generated_source, GENERATED_PATH, "exec")
        check_content(generated_source, GENERATED_PATH)
        selected[GENERATED_PATH] = generated_source
    return selected


def run_payment_tests(
    target: DemoTarget, revision: str, generated_source: str | None = None
) -> TestExecutionResult:
    started = monotonic()
    commit = None
    try:
        commit = resolve_revision(target, revision)
        snapshot = read_snapshot(target, commit)
        selected = select_test_files(snapshot, generated_source)
    except (RepositoryError, SyntaxError, UnicodeError, ValueError) as exc:
        message = (
            f"invalid generated Python at line {exc.lineno}"
            if isinstance(exc, SyntaxError)
            else str(exc)
        )
        return TestExecutionResult(
            status="invalid_input",
            revision=commit,
            infrastructure_errors=[message],
            duration_seconds=monotonic() - started,
        )

    try:
        with TemporaryDirectory(prefix="testpilot-run-") as directory:
            workspace = Path(directory) / "fixture"
            workspace.mkdir()
            for path, text in selected.items():
                destination = workspace / path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(text, encoding="utf-8", newline="\n")
                destination.chmod(0o444)
            for folder in (workspace, *(path for path in workspace.rglob("*") if path.is_dir())):
                folder.chmod(0o755)
            # Docker's --mount syntax treats commas as field separators.
            if "," in str(workspace):
                raise OSError("temporary workspace path contains a comma")
            name = f"testpilot-{uuid4().hex}"
            result = _run_container(workspace, name, generated_source is not None)
    except OSError:
        result = TestExecutionResult(
            status="infrastructure_error",
            infrastructure_errors=["could not stage or clean the workspace"],
        )
    result.revision = commit
    result.duration_seconds = monotonic() - started
    return result


def _run_container(workspace: Path, name: str, generated: bool) -> TestExecutionResult:
    try:
        process = _docker_process(
            build_run_command(workspace, name, generated=generated), TIMEOUT_SECONDS
        )
    except FileNotFoundError:
        return TestExecutionResult(
            status="infrastructure_error", infrastructure_errors=["Docker CLI is not installed"]
        )
    except subprocess.TimeoutExpired as exc:
        cleanup_error = _remove_container(name)
        return TestExecutionResult(
            status="timeout",
            stdout=_text(exc.stdout),
            stderr=_text(exc.stderr),
            infrastructure_errors=["container exceeded the execution time limit"]
            + ([cleanup_error] if cleanup_error else []),
        )
    except OSError:
        return TestExecutionResult(
            status="infrastructure_error", infrastructure_errors=["could not start Docker"]
        )
    if process.returncode:
        cleanup_error = _remove_container(name)
        return TestExecutionResult(
            status="infrastructure_error",
            docker_exit_code=process.returncode,
            stdout=_text(process.stdout),
            stderr=_text(process.stderr),
            infrastructure_errors=["Docker or the container driver failed"]
            + ([cleanup_error] if cleanup_error else []),
        )
    try:
        if len(process.stdout) > 4_000_000:
            raise ValueError("artifact envelope exceeds size limit")
        artifacts = RunArtifacts.model_validate_json(process.stdout)
    except (ValidationError, ValueError):
        return TestExecutionResult(
            status="infrastructure_error",
            docker_exit_code=process.returncode,
            infrastructure_errors=["container did not return a valid artifact envelope"],
            stderr=_text(process.stderr),
        )
    execution = parse_execution_artifacts(artifacts)
    execution.docker_exit_code = process.returncode
    if process.stderr:
        execution.stderr = _text(f"{execution.stderr}\n{_text(process.stderr)}")
    return execution
