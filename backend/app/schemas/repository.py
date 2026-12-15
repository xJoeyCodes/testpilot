from typing import Literal

from pydantic import BaseModel


class CodeSymbol(BaseModel):
    kind: Literal["function", "class", "import"]
    name: str
    start_line: int
    end_line: int


class LineSpan(BaseModel):
    start_line: int
    line_count: int


class ChangedPythonFile(BaseModel):
    path: str
    change: Literal["added", "modified", "deleted"]
    base_spans: list[LineSpan]
    candidate_spans: list[LineSpan]
    symbols: list[CodeSymbol]
    syntax_error: str | None = None


class SourceExcerpt(BaseModel):
    path: str
    revision: str
    start_line: int
    end_line: int
    text: str


class RepositoryContext(BaseModel):
    target: Literal["payment-api"]
    base_revision: str
    candidate_revision: str
    diff: str
    changed_files: list[ChangedPythonFile]
    source: list[SourceExcerpt]
    baseline_tests: list[SourceExcerpt]
    requirements: SourceExcerpt | None
    truncated: bool = False
