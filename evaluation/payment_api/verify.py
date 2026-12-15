"""Run the fixture and held-out suites on clean, temporary payment snapshots."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

EVALUATION = Path(__file__).resolve().parent
PROJECT = EVALUATION.parents[1]
FIXTURE = Path("demo_apps/payment_api")
PRIVATE_TESTS = Path("evaluation/payment_api/tests")
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache")


def run_suite(root: Path, tests: Path, label: str) -> tuple[int, set[str]]:
    report = root / f"{label}.xml"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(tests), f"--junitxml={report}"],
        cwd=root,
        check=False,
    )
    if not report.is_file():
        raise RuntimeError(f"{label} did not produce a test report")
    cases = ElementTree.parse(report).findall(".//testcase")
    if not cases or any(case.find("error") is not None for case in cases):
        raise RuntimeError(f"{label} did not complete normally")
    failures = {case.attrib["name"] for case in cases if case.find("failure") is not None}
    print(f"{label}: {len(cases) - len(failures)}/{len(cases)} passed", flush=True)
    return result.returncode, failures


def verify_variant(patch: Path | None, expected_failure: str | None) -> None:
    with TemporaryDirectory(prefix="testpilot-payment-") as directory:
        root = Path(directory)
        for name in ("app", "tests"):
            shutil.copytree(PROJECT / FIXTURE / name, root / FIXTURE / name, ignore=IGNORE)
        shutil.copy2(PROJECT / FIXTURE / "requirements.md", root / FIXTURE / "requirements.md")
        if patch is not None:
            for file in (root / FIXTURE / "app").rglob("*.py"):
                file.write_bytes(file.read_bytes().replace(b"\r\n", b"\n"))
            patch_input = patch.read_text(encoding="utf-8").encode("utf-8")
            subprocess.run(
                ["git", "apply", "--check", "-"], input=patch_input, cwd=root, check=True
            )
            subprocess.run(["git", "apply", "-"], input=patch_input, cwd=root, check=True)

        if run_suite(root, FIXTURE / "tests", "baseline") != (0, set()):
            raise RuntimeError("the payment baseline must pass")

        # Only the local evaluator gets these tests, after the baseline run.
        shutil.copytree(PROJECT / PRIVATE_TESTS, root / PRIVATE_TESTS, ignore=IGNORE)
        exit_code, failures = run_suite(root, PRIVATE_TESTS, "held-out")
        expected = {expected_failure} if expected_failure is not None else set()
        if exit_code != int(bool(expected)) or failures != expected:
            raise RuntimeError(f"unexpected held-out failures: {sorted(failures)}")


def main() -> None:
    print("\nDefault fixture", flush=True)
    verify_variant(None, None)
    for defect in json.loads((EVALUATION / "defects.json").read_text(encoding="utf-8")):
        patch = EVALUATION / defect["patch"]
        print(f"\nVariant: {patch.stem}", flush=True)
        verify_variant(patch, defect["expected_failure"])
    print("\nDefault fixture and all regression controls verified.", flush=True)


if __name__ == "__main__":
    main()
