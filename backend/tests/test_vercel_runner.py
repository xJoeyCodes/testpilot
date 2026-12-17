from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.app.qa import vercel_runner
from backend.app.qa.artifacts import RunArtifacts
from backend.app.qa.repository import BASELINE, SOURCE
from backend.app.qa.runner import GENERATED_PATH
from backend.app.qa.vercel_runner import REMOTE_DRIVER, VercelRunner


def test_vercel_runner_stages_only_approved_files_and_closes_sandbox(monkeypatch):
    monkeypatch.setattr(vercel_runner, "resolve_revision", lambda *_: "fixed-commit")
    snapshot = dict.fromkeys((*SOURCE, *BASELINE, ".env", "evaluation/answers.json"), "")
    monkeypatch.setattr(vercel_runner, "read_snapshot", lambda *_: snapshot)
    sandbox = MagicMock()
    session = MagicMock()
    session.__enter__.return_value = sandbox
    scopes = []

    def create(**options):
        scopes.append(options)
        return session

    monkeypatch.setattr(vercel_runner.sync, "create_sandbox", create)
    batch = MagicMock()
    sandbox.fs.batch.return_value = nullcontext(batch)
    sandbox.run_command.return_value = SimpleNamespace(
        returncode=0,
        stdout=RunArtifacts(
            exit_code=0,
            stdout="",
            stderr="",
            junit='<testsuite><testcase name="test_payment"/></testsuite>',
        )
        .model_dump_json()
        .encode(),
    )
    result = VercelRunner("snap_test")("payment-api", "candidate", "def test_payment(): pass")

    assert result.status == "passed" and result.revision == "fixed-commit"
    assert {call.args[0] for call in batch.write_bytes.call_args_list} == {
        *SOURCE,
        REMOTE_DRIVER,
        GENERATED_PATH,
    }
    assert scopes[0]["network_policy"].mode == "deny-all"
    assert scopes[0]["persistent"] is False
    assert "env" not in scopes[0] and "credentials" not in scopes[0]
    assert sandbox.run_command.call_args.args[1] == [REMOTE_DRIVER, GENERATED_PATH]
    assert sandbox.run_command.call_args.kwargs["kill_after"] == 45
    session.__exit__.assert_called_once_with(None, None, None)


def test_missing_vercel_snapshot_never_starts_an_execution(monkeypatch):
    monkeypatch.setattr(vercel_runner, "resolve_revision", lambda *_: "fixed-commit")
    monkeypatch.setattr(
        vercel_runner, "read_snapshot", lambda *_: dict.fromkeys((*SOURCE, *BASELINE), "")
    )
    connect = MagicMock()
    monkeypatch.setattr(vercel_runner.sync, "create_sandbox", connect)
    result = VercelRunner("")("payment-api", "candidate")
    assert result.status == "infrastructure_error"
    connect.assert_not_called()
