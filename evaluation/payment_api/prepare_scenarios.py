"""Install reproducible neutral Git refs using a private index, leaving the checkout untouched."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
BASE = "522dc4af96fccac8614ddf306265fc872518b9c0"
PATCH_REV = "2a10377885abef9158dd0bae2dbb2d9f45fa5b88"
PATCHES = ("idempotency", "insufficient_funds", "currency_precision")


def prepare_scenarios() -> dict[str, str]:
    prepared = {}
    with TemporaryDirectory() as directory:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(directory) / "index")}
        for role in ("AUTHOR", "COMMITTER"):
            env.update(
                {
                    f"GIT_{role}_NAME": "TestPilot",
                    f"GIT_{role}_EMAIL": "fixture@example.invalid",
                    f"GIT_{role}_DATE": "2025-01-01T00:00:00Z",
                }
            )

        def git(*args: str, data: bytes | None = None) -> bytes:
            return subprocess.check_output(["git", "-C", str(ROOT), *args], input=data, env=env)

        for index, name in enumerate(PATCHES, 1):
            ref = f"refs/testpilot/payment-{index}"
            git("read-tree", BASE)
            patch = git("show", f"{PATCH_REV}:evaluation/payment_api/patches/{name}.patch")
            git("apply", "--cached", "-", data=patch)
            tree = git("write-tree").decode().strip()
            commit = (
                git("commit-tree", tree, "-p", BASE, "-m", "Payment fixture candidate")
                .decode()
                .strip()
            )
            existing = subprocess.run(
                ["git", "-C", str(ROOT), "rev-parse", "--verify", ref], capture_output=True, env=env
            )
            if existing.returncode == 0 and existing.stdout.decode().strip() != commit:
                raise RuntimeError(f"Existing fixture ref differs: {ref}")
            if existing.returncode:
                git("update-ref", ref, commit, "0" * 40)
            prepared[f"payment-{index}"] = commit
    return prepared


def main() -> None:
    for scenario, commit in prepare_scenarios().items():
        print(f"refs/testpilot/{scenario} {commit}")


if __name__ == "__main__":
    main()
