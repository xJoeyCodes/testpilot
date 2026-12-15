from collections.abc import Callable
from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ValidationError

from backend.app.qa.context import build_repository_context
from backend.app.qa.repository import RepositoryError
from backend.app.qa.runner import run_payment_tests
from backend.app.schemas.execution import TestExecutionResult

from .contracts import (
    Analysis,
    Attempt,
    GeneratedSuite,
    Investigation,
    ModelCall,
    Report,
    RiskPlan,
    Stage,
    StageTrace,
)
from .model import ModelClient, WorkflowError
from .validation import assertion_signatures, check_plan, check_reference, validate_suite

PLAN = """Identify changed functions, regression risks and gaps in the existing tests.
For each missing scenario give the expected behaviour from a specific line of requirements.md
and cite a relevant source excerpt (path and absolute line). Choose up to five distinct test names.
Plan functional payment API tests with synthetic wallets and explicit expected balances."""
GENERATE = """Implement the plan as independent Pytest functions, one per planned test_name.
Write only def test_name(payments): functions, with assignments and simple assert comparisons.
A supplied function-scoped fixture makes real in-process HTTP calls to the approved app:
payments.wallet(currency, opening_string) returns a new wallet ID.
payments.pay(source_id, destination_id, currency, amount_string, key_string) returns a dict
with status_code and the JSON response fields. Assign each pay result to a local variable.
payments.balance(wallet_id) returns a fixed-scale decimal string. Include an explicit
assert payments.balance(wallet_id) == "expected amount" after transfers in every test.
Use only these methods, local variables, literal strings or integers and response subscripts.
Use USD or USDC and realistic boundary amounts. No decorators, imports or helper definitions.
If repairing syntax or collection, preserve the original financial expectations and assertions."""
INVESTIGATE = """Investigate the supplied observations with the requirements and source.
Use only the given evidence IDs and excerpt locations. Describe root cause as a hypothesis,
state the uncertainty, and suggest a corrective action. A candidate failure can be classified
as a likely application defect only with the corresponding test passing on the reference.
Distinguish test mistakes, dependency or environment problems and inconclusive runs."""


class GraphState(TypedDict):
    run: Analysis


def _results(run: Analysis) -> dict[str, TestExecutionResult]:
    attempt = run.attempts[-1] if run.attempts else None
    results = {
        "baseline.reference": run.baseline_reference,
        "baseline.candidate": run.baseline_candidate,
        "generated.reference": attempt.reference if attempt else None,
        "generated.candidate": attempt.candidate if attempt else None,
    }
    return {name: result for name, result in results.items() if result is not None}


def _regressions(results: dict[str, TestExecutionResult]) -> list[str]:
    failures = []
    for suite in ("baseline", "generated"):
        base = results.get(f"{suite}.reference")
        candidate = results.get(f"{suite}.candidate")
        if not base or base.status != "passed" or not candidate or candidate.status != "failed":
            continue
        passed = {(case.class_name, case.name) for case in base.tests if case.status == "passed"}
        failures.extend(
            f"{suite}: {case.class_name}::{case.name}"
            for case in candidate.tests
            if case.status == "failed" and (case.class_name, case.name) in passed
        )
    return failures


def _evidence(results: dict[str, TestExecutionResult]) -> dict:
    evidence = {}
    for key, result in results.items():
        evidence[key] = {
            "status": result.status,
            "exit_code": result.exit_code,
            "passed": result.passed,
            "failed": result.failed,
            "skipped": result.skipped,
            "errors": result.errors,
            "tests": [case.model_dump() for case in result.tests[:20]],
            "diagnostics": (result.infrastructure_errors + result.collection_errors)[:5],
            "stdout": result.stdout[:1500],
            "stderr": result.stderr[:1500],
        }
    return evidence


def analyse(
    initial: Analysis,
    model: ModelClient,
    save: Callable[[Analysis], None],
    *,
    retrieve=build_repository_context,
    execute=run_payment_tests,
) -> Analysis:
    def ask[T: BaseModel](run: Analysis, prompt: str, payload: dict, schema: type[T]) -> T:
        started = monotonic()
        call = ModelCall(stage=run.stage, model=model.name, latency_ms=0)
        try:
            reply = model.generate(prompt, payload, schema)
            call.input_tokens = reply.input_tokens
            call.output_tokens = reply.output_tokens
            call.total_tokens = reply.total_tokens
            output = schema.model_validate_json(reply.content)
            call.status = "completed"
            return output
        finally:
            call.latency_ms = round((monotonic() - started) * 1000)
            run.calls.append(call)

    def context(run: Analysis) -> None:
        scenario = run.scenario
        run.context = retrieve(scenario.target, scenario.reference, scenario.candidate)
        if not run.context.requirements:
            raise WorkflowError("Requirements are missing from the retrieved fixture.")

    def planning(run: Analysis) -> None:
        plan = ask(run, PLAN, {"context": run.context.model_dump()}, RiskPlan)
        check_plan(plan, run.context)
        run.plan = plan

    def generation(run: Analysis) -> None:
        payload = {"context": run.context.model_dump(), "plan": run.plan.model_dump()}
        if run.attempts:
            last = run.attempts[-1]
            payload["repair"] = {
                "prior_source": last.source,
                "syntax_error": last.validation_error,
                "collection_errors": [
                    msg[:1500]
                    for result in (last.candidate, last.reference)
                    if result
                    for msg in result.collection_errors[:3]
                ],
            }
        suite = ask(run, GENERATE, payload, GeneratedSuite)
        run.attempts.append(Attempt(source=suite.source))

    def validation(run: Analysis) -> None:
        attempt = run.attempts[-1]
        try:
            code = validate_suite(attempt.source, run.plan)
            if len(run.attempts) > 1 and run.attempts[0].executable_source:
                previous = assertion_signatures(run.attempts[0].source)
                if not previous.issubset(assertion_signatures(attempt.source)):
                    raise WorkflowError("Collection repair changed or removed a prior assertion.")
            attempt.executable_source = code
        except SyntaxError as exc:
            attempt.syntax_error = True
            attempt.validation_error = f"Syntax error on line {exc.lineno}: {exc.msg}"
        except (WorkflowError, RepositoryError) as exc:
            attempt.validation_error = str(exc)
        if attempt.validation_error and not (attempt.syntax_error and len(run.attempts) == 1):
            raise WorkflowError(attempt.validation_error)

    def execution(run: Analysis) -> None:
        target = run.scenario.target
        base, candidate = run.context.base_revision, run.context.candidate_revision
        attempt = run.attempts[-1]
        code = attempt.executable_source
        assert code is not None
        if run.baseline_candidate is None:
            run.baseline_candidate = execute(target, candidate)
            save(run)
            run.baseline_reference = execute(target, base)
            save(run)
        attempt.reference = execute(target, base, code)
        save(run)
        attempt.candidate = execute(target, candidate, code)

    def investigation(run: Analysis) -> None:
        results = _results(run)
        evidence = _evidence(results)
        findings = ask(
            run,
            INVESTIGATE,
            {
                "context": run.context.model_dump(),
                "plan": run.plan.model_dump(),
                "generated_source": run.attempts[-1].source,
                "evidence": evidence,
                "paired_failures": _regressions(results),
            },
            Investigation,
        )
        if set(findings.evidence_ids) - evidence.keys():
            raise WorkflowError("Investigation cited unavailable execution evidence.")
        if findings.classification == "likely_application_defect" and not findings.source_locations:
            raise WorkflowError("Application-defect hypothesis lacks a source citation.")
        for ref in findings.source_locations:
            check_reference(run.context, ref)
        if findings.classification == "likely_application_defect" and not _regressions(results):
            raise WorkflowError(
                "Application-defect hypothesis lacks a passing reference comparison."
            )
        run.investigation = findings

    def report(run: Analysis) -> None:
        results = _results(run)
        failures = _regressions(results)
        if failures:
            outcome, reason = (
                "regression_observed",
                "The same test passed on the reference and failed on the candidate.",
            )
        elif len(results) == 4 and all(
            r.status == "passed" and r.passed > 0 and r.skipped == 0 for r in results.values()
        ):
            outcome, reason = (
                "checks_passed",
                "Baseline and generated checks passed on both revisions.",
            )
        else:
            outcome, reason = (
                "inconclusive",
                "Execution evidence is incomplete or does not isolate a regression.",
            )
        run.report = Report(
            outcome=outcome, reason=reason, failing_tests=failures, attempts=len(run.attempts)
        )
        run.status = "error" if run.errors else "completed"

    def node(stage: Stage, action: Callable[[Analysis], None]):
        def wrapped(state: GraphState) -> GraphState:
            run = state["run"].model_copy(deep=True)
            run.stage, run.status = stage, "running"
            save(run)
            started = monotonic()
            error_count = len(run.errors)
            try:
                action(run)
            except (WorkflowError, RepositoryError) as exc:
                run.errors.append(f"{stage}: {exc}")
            except ValidationError:
                run.errors.append(f"{stage}: structured response failed schema validation")
            except Exception as exc:
                # Provider error bodies can contain prompts or secrets.
                run.errors.append(f"{stage}: {type(exc).__name__}")
            diagnostics = run.errors[error_count:]
            if stage == "validation" and run.attempts and run.attempts[-1].validation_error:
                diagnostics = diagnostics or [run.attempts[-1].validation_error]
            if stage == "execution":
                for name, result in _results(run).items():
                    if result.status not in {"passed", "failed"}:
                        diagnostics.append(f"{name}: {result.status}")
                        diagnostics.extend(result.infrastructure_errors + result.collection_errors)
            run.traces.append(
                StageTrace(
                    stage=stage,
                    status="error" if diagnostics else "completed",
                    duration_ms=round((monotonic() - started) * 1000),
                    errors=diagnostics,
                )
            )
            save(run)
            return {"run": run}

        return wrapped

    def after_execution(state: GraphState) -> str:
        run = state["run"]
        if run.errors:
            return "report"
        attempt = run.attempts[-1]
        statuses = {attempt.reference.status, attempt.candidate.status}
        if (
            len(run.attempts) == 1
            and "collection_error" in statuses
            and not any(r.failed for r in (attempt.reference, attempt.candidate))
        ):
            return "generation"
        if any(r.status != "passed" or not r.passed or r.skipped for r in _results(run).values()):
            return "investigation"
        return "report"

    graph = StateGraph(GraphState)
    for stage, action in (
        ("context", context),
        ("planning", planning),
        ("generation", generation),
        ("validation", validation),
        ("execution", execution),
        ("investigation", investigation),
        ("report", report),
    ):
        graph.add_node(stage, node(stage, action))
    graph.add_edge(START, "context")
    for current, following in (
        ("context", "planning"),
        ("planning", "generation"),
        ("generation", "validation"),
    ):
        graph.add_conditional_edges(
            current, lambda s, dest=following: "report" if s["run"].errors else dest
        )
    graph.add_conditional_edges(
        "validation",
        lambda s: (
            "report"
            if s["run"].errors
            else "generation"
            if s["run"].attempts[-1].syntax_error
            else "execution"
        ),
    )
    graph.add_conditional_edges("execution", after_execution)
    graph.add_edge("investigation", "report")
    graph.add_edge("report", END)
    with tracing_context(enabled=False):
        return graph.compile().invoke({"run": initial})["run"]
