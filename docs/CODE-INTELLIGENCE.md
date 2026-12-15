# Code intelligence and test execution

## Build repository context

From the TestPilot checkout, with Git and uv installed:

```shell
uv sync --locked
uv run --locked python -m backend.app.qa context ca8444d 522dc4a
```

The example compares the commits before and after the initial payment API implementation. For a regression comparison, apply a Step 2 patch on a separate local fixture branch and commit its source changes. Pass the clean and candidate revisions to the command. Keep candidate branch and commit names neutral.

The Python entry point is `build_repository_context("payment-api", base, candidate)`. The target maps to the current TestPilot checkout and a fixed set of payment source files, its baseline tests, and requirements. Git resolves the revisions to commit IDs. The collector reads regular tracked blobs directly and generates a source-only diff with external diff drivers and text conversion disabled. It uses AST to locate functions, classes, and imports, prioritises symbols overlapping changed lines, and uses keywords and symbols to select related excerpts.

Context includes commit IDs, changed paths, line spans on both sides of the diff, and line numbers for excerpts. The collector bounds file size, diff length, excerpt length, and the number of symbols and hunks. It rejects approved files containing common credential patterns. The exact path allowlist keeps environment files, Git metadata, evaluation files, and unrelated content outside the snapshot. The credential check is a heuristic over a controlled fixture.

## Run tests in Docker

Install a local Docker Engine or Docker Desktop in Linux-container mode. The runner uses the default local Docker socket on Linux/macOS or the standard Docker Engine named pipe on Windows. Docker Desktop must be able to bind-mount the local temporary directory. The image build needs network access to fetch the base image, uv, and locked dependencies. [Docker run reference](https://docs.docker.com/reference/cli/docker/container/run/)

Build the image once, from the repository root:

```shell
docker build -f docker/payment-runner/Dockerfile -t testpilot-payment-runner:step3 .
```

Run the fixture baseline or provide a single generated Pytest file:

```shell
uv run --locked python -m backend.app.qa run HEAD
uv run --locked python -m backend.app.qa run HEAD --generated path/to/test_generated.py
```

The runner copies committed app files and the selected tests into a disposable directory. It mounts that directory read-only into a non-root container with a read-only root filesystem, a 16 MiB scratch filesystem, no external network, no added credentials or Docker socket, and no Linux capabilities. It limits CPU to one core, memory and swap combined to 384 MiB, processes to 64, and wall time to 45 seconds. Each invocation uses the already-built local image. The runner requests forced removal on timeout and reports cleanup errors.

Python syntax is compiled without importing or executing the generated file on the host. Syntax validation is not a security sandbox. The Docker configuration is intended for controlled local QA fixtures. The runner reports missing Docker, a missing image, and startup problems as infrastructure errors and has no host execution path.

The in-container driver runs Pytest under Coverage.py and reads JUnit XML, coverage JSON, and bounded stdout and stderr from scratch storage. It returns those artifacts through a JSON envelope. The host parses them into per-test outcomes and summary counts. Collection errors, test setup or teardown errors, timeouts, and infrastructure failures get distinct statuses. Coverage is optional when a usable report is unavailable. [Coverage.py JSON report](https://coverage.readthedocs.io/en/latest/commands/cmd_json.html)
