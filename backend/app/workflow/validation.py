import ast
from pathlib import Path

from backend.app.qa.repository import check_content
from backend.app.schemas.repository import RepositoryContext

from .contracts import Reference, RiskPlan
from .model import WorkflowError


def check_reference(context: RepositoryContext, ref: Reference) -> None:
    excerpts = [*context.source, *context.baseline_tests]
    if context.requirements:
        excerpts.append(context.requirements)
    if not any(e.path == ref.path and e.start_line <= ref.line <= e.end_line for e in excerpts):
        raise WorkflowError("Source citation is outside the retrieved excerpts.")


def check_plan(plan: RiskPlan, context: RepositoryContext) -> None:
    req = context.requirements
    if not req:
        raise WorkflowError("The fixture has no retrieved requirements.")
    if len({s.test_name for s in plan.scenarios}) != len(plan.scenarios):
        raise WorkflowError("The test plan contains duplicate test names.")
    for case in plan.scenarios:
        index = case.requirement_line - req.start_line
        lines = req.text.splitlines()
        if not 0 <= index < len(lines) or not lines[index].strip().startswith("-"):
            raise WorkflowError("Expected behaviour must cite a retrieved requirement.")
        check_reference(context, case.supporting_source)


FIXTURE = Path(__file__).with_name("payment_fixture.txt")
METHODS = {"wallet": 2, "pay": 5, "balance": 1}


def _expression(node: ast.expr, names: set[str]) -> None:
    if isinstance(node, ast.Constant) and type(node.value) in {str, int}:
        return
    if isinstance(node, ast.Name) and node.id in names:
        return
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        if (
            isinstance(node.value, ast.Name)
            and node.value.id in names
            and node.slice.value in {"id", "status", "status_code", "amount", "detail"}
        ):
            return
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        fn = node.func
        if (
            isinstance(fn.value, ast.Name)
            and fn.value.id == "payments"
            and METHODS.get(fn.attr) == len(node.args)
            and not node.keywords
        ):
            for arg in node.args:
                _expression(arg, names)
            return
    raise WorkflowError("Generated expression is outside the payment test interface.")


def validate_suite(source: str, plan: RiskPlan) -> str:
    tree = ast.parse(source)
    compile(tree, "<payment-tests>", "exec")
    check_content(source, "generated/test_generated.py")
    expected = {case.test_name for case in plan.scenarios}
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or fn.name not in expected:
            raise WorkflowError("Expected one test function per planned scenario.")
        expected.remove(fn.name)
        args = fn.args
        if (
            fn.decorator_list
            or fn.returns
            or fn.type_params
            or args.defaults
            or args.posonlyargs
            or args.kwonlyargs
            or args.vararg
            or args.kwarg
            or len(args.args) != 1
            or args.args[0].arg != "payments"
            or args.args[0].annotation
        ):
            raise WorkflowError("Each test must take only the payments fixture.")
        names = set()
        state_asserted = paid = False
        for stmt in fn.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
                name = stmt.targets[0]
                if not isinstance(name, ast.Name) or name.id == "payments":
                    raise WorkflowError("Expected a local test variable.")
                _expression(stmt.value, names)
                paid |= isinstance(stmt.value, ast.Call) and stmt.value.func.attr == "pay"
                names.add(name.id)
            elif isinstance(stmt, ast.Assert) and stmt.msg is None:
                test = stmt.test
                if (
                    not isinstance(test, ast.Compare)
                    or len(test.ops) != 1
                    or not isinstance(test.ops[0], (ast.Eq, ast.NotEq))
                ):
                    raise WorkflowError("Expected an equality or inequality assertion.")
                _expression(test.left, names)
                right = test.comparators[0]
                _expression(right, names)
                state_asserted |= (
                    paid
                    and isinstance(test.left, ast.Call)
                    and test.left.func.attr == "balance"
                    and isinstance(test.ops[0], ast.Eq)
                    and isinstance(right, ast.Constant)
                    and isinstance(right.value, str)
                )
            else:
                raise WorkflowError("Only payment assignments and assertions are supported.")
        if not paid or not state_asserted:
            raise WorkflowError(
                "Each payment test must transfer and assert an expected wallet balance."
            )
    if expected:
        raise WorkflowError("Generated suite omitted a planned scenario.")
    return FIXTURE.read_text(encoding="utf-8") + "\n\n" + source


def assertion_signatures(source: str) -> set[tuple[str, str]]:
    """Track the executable assertions of a validated suite across collection repair."""
    return {
        (fn.name, ast.dump(stmt))
        for fn in ast.parse(source).body
        for stmt in fn.body
        if isinstance(stmt, ast.Assert)
    }
