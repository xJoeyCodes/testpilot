import os
import re
import subprocess
from pathlib import Path
from typing import Literal

DemoTarget = Literal["payment-api"]
PAYMENT = "demo_apps/payment_api"
SOURCE = tuple(f"{PAYMENT}/app/{name}.py" for name in ("__init__", "ledger", "main", "models"))
BASELINE = (f"{PAYMENT}/tests/test_payments.py",)
REQUIREMENTS = f"{PAYMENT}/requirements.md"
APPROVED_FILES = (*SOURCE, *BASELINE, REQUIREMENTS)
MAX_BLOB_BYTES = 32_000

_ROOT = Path(__file__).resolve().parents[3]
_REVISION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}")
_SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"\b(?:AIza[\w-]{35}|gh[pousr]_\w{30,}|github_pat_[\w_]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b|"
    r"https?://[^\s/@]+:[^\s/@]+@|"
    r"""(?im:\b[\w-]*(?:api[_-]?key|password|token|secret)\s*[:=]\s*["'][^"'\n]+["'])"""
)


class RepositoryError(ValueError):
    pass


def approved_repository(target: DemoTarget) -> Path:
    if target != "payment-api":
        raise RepositoryError("unknown demo target")
    return _ROOT


def _git(repo: Path, *args: str) -> bytes:
    if not (repo / ".git").exists():
        raise RepositoryError("approved repository has no Git metadata")
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith("GIT_")}
    try:
        result = subprocess.run(
            [
                "git",
                "-c",
                f"safe.directory={repo.as_posix()}",
                "--no-replace-objects",
                "-C",
                str(repo),
                *args,
            ],
            capture_output=True,
            env=env,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RepositoryError("local Git is unavailable or timed out") from exc
    if result.returncode:
        raise RepositoryError("Git operation failed for the approved fixture")
    return result.stdout


def resolve_revision(target: DemoTarget, revision: str) -> str:
    repo = approved_repository(target)
    if not _REVISION.fullmatch(revision) or ".." in revision:
        raise RepositoryError("use a local branch, tag, or commit ID")
    commit = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
    return commit.decode("ascii").strip()


def check_content(text: str, path: str) -> None:
    if _SECRET.search(text):
        raise RepositoryError(f"possible credential in approved file: {path}")


def read_snapshot(target: DemoTarget, commit: str) -> dict[str, str]:
    repo = approved_repository(target)
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        raise RepositoryError("an immutable commit ID is required")
    entries = _git(repo, "ls-tree", "-rlz", "--full-tree", commit, "--", *APPROVED_FILES)
    files: dict[str, str] = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        meta, raw_path = entry.split(b"\t", 1)
        mode, object_type, blob, size = meta.split()
        path = raw_path.decode("utf-8")
        if (
            path not in APPROVED_FILES
            or object_type != b"blob"
            or mode not in (b"100644", b"100755")
        ):
            raise RepositoryError("approved fixture paths must be regular tracked files")
        if int(size) > MAX_BLOB_BYTES:
            raise RepositoryError(f"approved file exceeds size limit: {path}")
        try:
            text = _git(repo, "cat-file", "blob", blob.decode("ascii")).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise RepositoryError(f"approved file is not UTF-8: {path}") from exc
        check_content(text, path)
        files[path] = text
    return files


def source_diff(target: DemoTarget, base: str, candidate: str) -> str:
    if any(not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", ref) for ref in (base, candidate)):
        raise RepositoryError("immutable commit IDs are required")
    return _git(
        approved_repository(target),
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--text",
        "--no-color",
        "--no-renames",
        "--no-relative",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--unified=0",
        base,
        candidate,
        "--",
        *SOURCE,
    ).decode("utf-8")
