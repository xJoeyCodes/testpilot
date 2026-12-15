# Local payment evaluation

Run from the repository root with the locked environment:

```shell
uv run --locked python evaluation/payment_api/verify.py
```

The evaluator starts with the clean fixture, then copies it afresh for each patch listed in `defects.json`. It applies each patch only inside a temporary directory and checks the baseline suite before loading the held-out tests. The default fixture must pass both suites. Each variant must keep the baseline green and fail its expected held-out test. A collection error or unexpected failure fails verification.

For TestPilot inputs, export only `demo_apps/payment_api/app/`, `demo_apps/payment_api/tests/`, `demo_apps/payment_api/requirements.md`, and a source-only diff between the clean and altered copies of `app/`. Use neutral candidate IDs. Keep this evaluation directory, patch filenames, defect metadata, held-out execution output, and full Git history outside the model's input. Generate the diff from the isolated fixture, using relative app paths.
