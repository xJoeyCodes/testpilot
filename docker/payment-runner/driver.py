"""Execute Pytest in the container and return one JSON artifact envelope."""

import json
import os
import subprocess
import sys
from pathlib import Path

SCRATCH = Path("/tmp")
REPORT_LIMIT = 256_000
LOG_LIMIT = 32_000


def read_artifact(name: str, limit: int, *, truncate: bool = False) -> str | None:
    path = SCRATCH / name
    try:
        with path.open("rb") as file:
            content = file.read(limit + 1)
    except OSError:
        return None
    if len(content) > limit:
        if not truncate:
            return None
        marker = b"\n[output truncated]"
        content = content[: limit - len(marker)] + marker
    return content.decode("utf-8", errors="replace")


def main() -> None:
    env = {
        **os.environ,
        "COVERAGE_FILE": "/tmp/.coverage",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    with (
        (SCRATCH / "stdout").open("wb") as stdout,
        (SCRATCH / "stderr").open("wb") as stderr,
    ):
        tests = subprocess.run(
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
                "--junitxml=/tmp/junit.xml",
                "-o",
                "junit_logging=system-out",
                "--",
                *sys.argv[1:],
            ],
            stdout=stdout,
            stderr=stderr,
            env=env,
            check=False,
        )
        coverage = subprocess.run(
            [sys.executable, "-m", "coverage", "json", "-o", "/tmp/coverage.json"],
            stdout=stdout,
            stderr=stderr,
            env=env,
            check=False,
        )
    print(
        json.dumps(
            {
                "exit_code": tests.returncode if tests.returncode >= 0 else 128 - tests.returncode,
                "stdout": read_artifact("stdout", LOG_LIMIT, truncate=True) or "",
                "stderr": read_artifact("stderr", LOG_LIMIT, truncate=True) or "",
                "junit": read_artifact("junit.xml", REPORT_LIMIT),
                "coverage": read_artifact("coverage.json", REPORT_LIMIT)
                if not coverage.returncode
                else None,
            }
        )
    )


if __name__ == "__main__":
    main()
