import ast
import keyword
import re

from backend.app.schemas.repository import (
    ChangedPythonFile,
    CodeSymbol,
    LineSpan,
    RepositoryContext,
    SourceExcerpt,
)

from .repository import (
    BASELINE,
    REQUIREMENTS,
    SOURCE,
    DemoTarget,
    read_snapshot,
    resolve_revision,
    source_diff,
)

DIFF_LIMIT = 6_000
EXCERPT_LIMIT = 2_000
REQUIREMENTS_LIMIT = 4_000
SYMBOL_LIMIT = 20
SPAN_LIMIT = 20

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
_TOKEN = re.compile(r"[A-Za-z][A-Za-z_0-9]{2,}")


def _terms(text: str) -> set[str]:
    tokens = {word.lower() for word in _TOKEN.findall(text) if not keyword.iskeyword(word)}
    return tokens | {part for token in tokens for part in token.split("_") if len(part) >= 3}


def _symbols(text: str) -> tuple[list[CodeSymbol], str | None]:
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [], f"Python syntax error at line {exc.lineno}"
    result = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            kind, name = "function", node.name
        elif isinstance(node, ast.ClassDef):
            kind, name = "class", node.name
        elif isinstance(node, ast.Import | ast.ImportFrom):
            kind, name = "import", ast.unparse(node)
        else:
            continue
        result.append(
            CodeSymbol(kind=kind, name=name[:100], start_line=node.lineno, end_line=node.end_lineno)
        )
    return sorted(result, key=lambda item: item.start_line), None


def _excerpt(path: str, revision: str, text: str, anchor: int, limit: int) -> SourceExcerpt:
    lines = text.splitlines()
    start = max(1, min(anchor, len(lines)) - 4)
    excerpt = "\n".join(lines[start - 1 :])[:limit]
    return SourceExcerpt(
        path=path,
        revision=revision,
        start_line=start,
        end_line=start + max(0, len(excerpt.split("\n")) - 1),
        text=excerpt,
    )


def _related_excerpt(path: str, revision: str, text: str, terms: set[str]) -> SourceExcerpt:
    symbols, _ = _symbols(text)
    matches = [
        (len(terms & _terms(symbol.name)), symbol.start_line)
        for symbol in symbols
        if symbol.kind != "import"
    ]
    anchor = max(matches, default=(0, 1), key=lambda pair: pair[0])
    return _excerpt(path, revision, text, anchor[1] if anchor[0] else 1, EXCERPT_LIMIT)


def build_repository_context(target: DemoTarget, base: str, candidate: str) -> RepositoryContext:
    base_id = resolve_revision(target, base)
    candidate_id = resolve_revision(target, candidate)
    before = read_snapshot(target, base_id)
    after = read_snapshot(target, candidate_id)
    diff = source_diff(target, base_id, candidate_id)
    terms = _terms("\n".join(line[1:] for line in diff.splitlines() if line[:1] in "+-"))
    changed = []
    source = []
    truncated = len(diff) > DIFF_LIMIT

    for path in SOURCE:
        if before.get(path) == after.get(path):
            continue
        present = path in after
        text = after[path] if present else before[path]
        revision = candidate_id if present else base_id
        header = f"diff --git a/{path} b/{path}\n"
        hunks = (
            _HUNK.findall(diff.split(header, 1)[-1].split("\ndiff --git ", 1)[0])
            if header in diff
            else []
        )
        old_spans = [
            LineSpan(start_line=int(old), line_count=int(count or 1)) for old, count, _, _ in hunks
        ]
        new_spans = [
            LineSpan(start_line=int(new), line_count=int(count or 1)) for _, _, new, count in hunks
        ]
        spans = new_spans if present else old_spans
        symbols, syntax_error = _symbols(text)
        symbols.sort(
            key=lambda symbol: (
                not any(
                    span.line_count
                    and span.start_line <= symbol.end_line
                    and span.start_line + span.line_count > symbol.start_line
                    for span in spans
                )
            )
        )
        truncated |= len(symbols) > SYMBOL_LIMIT or len(hunks) > SPAN_LIMIT
        changed.append(
            ChangedPythonFile(
                path=path,
                change=("modified" if path in before else "added") if present else "deleted",
                base_spans=old_spans[:SPAN_LIMIT],
                candidate_spans=new_spans[:SPAN_LIMIT],
                symbols=symbols[:SYMBOL_LIMIT],
                syntax_error=syntax_error,
            )
        )
        terms.update(symbol.name.lower() for symbol in symbols[:SYMBOL_LIMIT])
        source.append(
            _excerpt(path, revision, text, spans[0].start_line if spans else 1, EXCERPT_LIMIT)
        )

    related = [path for path in SOURCE if path in after and before.get(path) == after[path]]
    related.sort(key=lambda path: len(terms & _terms(after[path])), reverse=True)
    source.extend(
        _related_excerpt(path, candidate_id, after[path], terms)
        for path in related[:2]
        if terms & _terms(after[path])
    )
    return RepositoryContext(
        target=target,
        base_revision=base_id,
        candidate_revision=candidate_id,
        diff=diff[:DIFF_LIMIT],
        changed_files=changed,
        source=source,
        baseline_tests=[
            _related_excerpt(path, candidate_id, after[path], terms)
            for path in BASELINE
            if path in after
        ],
        requirements=(
            _excerpt(REQUIREMENTS, candidate_id, after[REQUIREMENTS], 1, REQUIREMENTS_LIMIT)
            if REQUIREMENTS in after
            else None
        ),
        truncated=truncated
        or any(len(item.text) == EXCERPT_LIMIT for item in source)
        or any(len(after[path]) > EXCERPT_LIMIT for path in BASELINE if path in after)
        or len(after.get(REQUIREMENTS, "")) > REQUIREMENTS_LIMIT,
    )
