"""Prepare a dependency-only Vercel Sandbox snapshot with the locked test group."""

from pathlib import Path

from vercel.sandbox import SandboxError, SandboxResources, sync

ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    try:
        with sync.create_sandbox(
            persistent=False,
            execution_time_limit=270,
            resources=SandboxResources(vcpus=1),
        ) as sandbox:
            with sandbox.fs.batch() as files:
                for name in ("pyproject.toml", "uv.lock", ".python-version"):
                    files.write_bytes(name, (ROOT / name).read_bytes())
            installed = sandbox.run_command(
                "python3",
                ["-m", "pip", "install", "--user", "uv==0.13.15"],
                kill_after=80,
                capture_output=True,
            )
            if installed.returncode:
                print("Vercel Sandbox could not install the pinned uv package.")
                return 1
            dependencies = sandbox.run_command(
                "python3",
                [
                    "-m",
                    "uv",
                    "sync",
                    "--locked",
                    "--python",
                    "3.12",
                    "--only-group",
                    "test",
                    "--no-install-project",
                ],
                kill_after=150,
                capture_output=True,
            )
            if dependencies.returncode:
                print("Vercel Sandbox could not install the locked payment test dependencies.")
                return 1
            print(f"TESTPILOT_RUNNER_SNAPSHOT_ID={sandbox.snapshot().id}")
    except (SandboxError, OSError, ValueError):
        print("Could not prepare a Vercel snapshot. Check SDK credentials and project access.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
