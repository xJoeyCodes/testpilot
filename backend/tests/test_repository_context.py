import subprocess
from pathlib import Path

import pytest

from backend.app.qa import repository
from backend.app.qa.context import DIFF_LIMIT, build_repository_context
from backend.app.qa.repository import BASELINE, REQUIREMENTS, SOURCE, RepositoryError

LEDGER = SOURCE[1]


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            *args,
        ],
        text=True,
    ).strip()


def commit(root: Path, files: dict[str, str]) -> str:
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "private label that must not leak")
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def fixture_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    git(tmp_path, "init", "-q")
    monkeypatch.setattr(repository, "_ROOT", tmp_path)
    return tmp_path


def test_context_uses_immutable_source_and_excludes_private_paths(fixture_repo: Path) -> None:
    before = (
        "from decimal import Decimal\n\nclass Ledger:\n    def transfer(self):\n        return 1\n"
    )
    base = commit(
        fixture_repo,
        {
            LEDGER: before,
            SOURCE[3]: "def transfer_amount():\n    return 'USD'\n",
            BASELINE[0]: "def test_transfer():\n    assert True\n",
            REQUIREMENTS: "Transfers should preserve balances.\n",
        },
    )
    candidate = commit(
        fixture_repo,
        {
            LEDGER: before.replace("return 1", "return 2"),
            "evaluation/held_out.py": "HELD_OUT_PRIVATE_MARKER",
            ".env": "ENV_PRIVATE_MARKER",
            "unrelated.py": "UNRELATED_PRIVATE_MARKER",
            f"{SOURCE[0].rsplit('/', 1)[0]}/credentials.py": "NESTED_PRIVATE_MARKER",
        },
    )
    (fixture_repo / LEDGER).write_text("DIRTY_TREE_MARKER", encoding="utf-8")

    result = build_repository_context("payment-api", base, candidate)
    assert (result.base_revision, result.candidate_revision) == (base, candidate)
    assert [item.path for item in result.changed_files] == [LEDGER]
    changed = result.changed_files[0]
    assert [(span.start_line, span.line_count) for span in changed.candidate_spans] == [(5, 1)]
    assert {(symbol.kind, symbol.start_line) for symbol in changed.symbols} == {
        ("import", 1),
        ("class", 3),
        ("function", 4),
    }
    assert result.source[0].revision == candidate
    assert any(item.path == SOURCE[3] for item in result.source)
    assert "test_transfer" in result.baseline_tests[0].text
    assert result.requirements is not None and result.requirements.path == REQUIREMENTS
    assert "return 2" in result.diff
    assert "MARKER" not in result.model_dump_json()
    assert "private label" not in result.model_dump_json()


def test_large_diff_is_bounded(fixture_repo: Path) -> None:
    base = commit(fixture_repo, {LEDGER: "def transfer():\n    return 1\n"})
    candidate = commit(fixture_repo, {LEDGER: f"def transfer():\n    return {'a' * 10_000!r}\n"})

    result = build_repository_context("payment-api", base, candidate)

    assert len(result.diff) == DIFF_LIMIT and result.truncated
    assert len(result.source[0].text) <= 2_000


def test_secret_like_source_rejected_without_echoing_value(fixture_repo: Path) -> None:
    base = commit(fixture_repo, {LEDGER: "def transfer():\n    return 1\n"})
    candidate = commit(
        fixture_repo, {LEDGER: "TESTPILOT_GEMINI_API_KEY = 'example-sensitive-value'\n"}
    )

    with pytest.raises(RepositoryError, match="possible credential") as error:
        build_repository_context("payment-api", base, candidate)
    assert "example-sensitive-value" not in str(error.value)


def test_unapproved_target_and_git_options_are_rejected() -> None:
    with pytest.raises(RepositoryError, match="unknown demo target"):
        repository.resolve_revision("../unapproved", "HEAD")
    with pytest.raises(RepositoryError, match="local branch"):
        repository.resolve_revision("payment-api", "--help")
