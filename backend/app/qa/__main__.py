import argparse
from pathlib import Path

from .context import build_repository_context
from .repository import MAX_BLOB_BYTES, RepositoryError
from .runner import run_payment_tests


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect or test the approved payment fixture")
    actions = parser.add_subparsers(dest="action", required=True)
    context = actions.add_parser(
        "context", help="build model-ready context from two local revisions"
    )
    context.add_argument("base")
    context.add_argument("candidate")
    run = actions.add_parser("run", help="execute in the prebuilt Docker image")
    run.add_argument("revision")
    run.add_argument("--generated", type=Path, help="local Python test file to stage")
    args = parser.parse_args()

    if args.action == "context":
        try:
            result = build_repository_context("payment-api", args.base, args.candidate)
        except RepositoryError as exc:
            parser.error(str(exc))
        print(result.model_dump_json(indent=2))
        return 0

    test = None
    if args.generated is not None:
        try:
            with args.generated.open("rb") as file:
                data = file.read(MAX_BLOB_BYTES + 1)
            if len(data) > MAX_BLOB_BYTES:
                parser.error("generated test exceeds size limit")
            test = data.decode("utf-8")
        except (OSError, UnicodeError):
            parser.error("generated test must be a readable UTF-8 file")
    execution = run_payment_tests("payment-api", args.revision, test)
    print(execution.model_dump_json(indent=2))
    return 0 if execution.status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
