"""Typed artifacts exchanged between pipeline stages."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

CATEGORIES = [
    "feature_implementation",
    "bug_fix",
    "api_enhancement",
    "data_validation",
    "database_backend",
    "edge_case_handling",
    "integration",
    "refactoring",
]

DIFFICULTIES = ["easy", "medium", "hard"]


def _asdict(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj):
        return {k: _asdict(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: _asdict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_asdict(v) for v in obj]
    return obj


@dataclass
class Symbol:
    """A named code entity discovered by static analysis."""

    name: str
    kind: str                     # function | method | class | route
    path: str
    lineno: int
    end_lineno: int
    signature: str = ""
    docstring: str = ""
    parent: Optional[str] = None
    decorators: List[str] = field(default_factory=list)
    http_method: Optional[str] = None
    http_path: Optional[str] = None
    calls: List[str] = field(default_factory=list)

    @property
    def qualname(self) -> str:
        return f"{self.parent}.{self.name}" if self.parent else self.name


@dataclass
class ModuleInfo:
    path: str
    language: str
    loc: int
    imports: List[str] = field(default_factory=list)
    symbols: List[Symbol] = field(default_factory=list)
    sha256: str = ""
    is_test: bool = False


@dataclass
class RepoContext:
    """Compact, LLM-ready description of an ingested repository."""

    root: str
    name: str
    content_hash: str
    git_commit: Optional[str] = None
    git_dirty: bool = False
    languages: Dict[str, int] = field(default_factory=dict)
    frameworks: List[str] = field(default_factory=list)
    dependencies: Dict[str, List[str]] = field(default_factory=dict)
    entrypoints: List[str] = field(default_factory=list)
    test_framework: Optional[str] = None
    test_command: List[str] = field(default_factory=list)
    test_paths: List[str] = field(default_factory=list)
    modules: List[ModuleInfo] = field(default_factory=list)
    routes: List[Symbol] = field(default_factory=list)
    conventions: List[str] = field(default_factory=list)
    file_count: int = 0
    total_loc: int = 0
    skipped: Dict[str, int] = field(default_factory=dict)

    # ---- query helpers used by recipes -------------------------------------
    def module(self, path: str) -> Optional[ModuleInfo]:
        for m in self.modules:
            if m.path == path:
                return m
        return None

    def source_modules(self) -> List[ModuleInfo]:
        return [m for m in self.modules if not m.is_test]

    def find_symbol(self, name: str, kind: Optional[str] = None) -> Optional[Symbol]:
        for m in self.modules:
            for s in m.symbols:
                if s.name == name and (kind is None or s.kind == kind):
                    return s
        return None

    def symbols(self, kind: Optional[str] = None) -> List[Symbol]:
        out = []
        for m in self.source_modules():
            for s in m.symbols:
                if kind is None or s.kind == kind:
                    out.append(s)
        return out

    def has_route(self, method: str, path: str) -> bool:
        return any(
            r.http_method == method.upper() and r.http_path == path for r in self.routes
        )

    def summary(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "content_hash": self.content_hash,
            "git_commit": self.git_commit,
            "languages": self.languages,
            "frameworks": self.frameworks,
            "entrypoints": self.entrypoints,
            "test_framework": self.test_framework,
            "test_command": self.test_command,
            "file_count": self.file_count,
            "total_loc": self.total_loc,
            "module_count": len(self.source_modules()),
            "symbol_count": len(self.symbols()),
            "route_count": len(self.routes),
            "conventions": self.conventions,
        }


@dataclass
class PatchOp:
    """One deterministic, anchored file mutation."""

    op: str                       # create | replace_once | append
    path: str
    old: str = ""
    new: str = ""
    content: str = ""


@dataclass
class TaskSpec:
    """Candidate-facing task specification."""

    task_id: str
    title: str
    category: str
    difficulty: str
    problem_statement: str
    business_context: str
    existing_behavior: str
    expected_behavior: str
    functional_requirements: List[str] = field(default_factory=list)
    non_functional_requirements: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    relevant_modules: List[str] = field(default_factory=list)
    grounded_symbols: List[str] = field(default_factory=list)
    estimated_scope: str = ""
    technical_assumptions: List[str] = field(default_factory=list)
    test_expectations: List[str] = field(default_factory=list)
    prose_source: str = "deterministic-template"
    # the exact starting repository version this challenge was generated against
    source_repository: str = ""
    source_git_commit: Optional[str] = None
    source_content_hash: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return _asdict(self)


@dataclass
class GeneratedTests:
    path: str
    source: str
    test_names: List[str] = field(default_factory=list)
    scenario_kinds: List[str] = field(default_factory=list)


@dataclass
class Challenge:
    """A task plus its hidden reference solution and acceptance tests."""

    spec: TaskSpec
    recipe: str
    patch: List[PatchOp]
    tests: GeneratedTests
    regression_paths: List[str] = field(default_factory=list)
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return _asdict(self)


@dataclass
class TestOutcome:
    name: str
    status: str                   # passed | failed | error | skipped
    message: str = ""
    duration_s: float = 0.0


@dataclass
class SuiteResult:
    label: str
    command: List[str]
    exit_code: int
    duration_s: float
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    outcomes: List[TestOutcome] = field(default_factory=list)
    stdout_tail: str = ""
    environment_failure: bool = False
    note: str = ""

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.environment_failure

    def status_map(self) -> Dict[str, str]:
        return {o.name: o.status for o in self.outcomes}


@dataclass
class ValidationResult:
    task_id: str
    verdict: str                  # VALIDATED | REJECTED | ENVIRONMENT_ERROR
    reasons: List[str] = field(default_factory=list)
    checks: Dict[str, bool] = field(default_factory=dict)
    baseline_suite: Optional[SuiteResult] = None
    baseline_acceptance: Optional[SuiteResult] = None
    reference_acceptance: Optional[SuiteResult] = None
    reference_regression: Optional[SuiteResult] = None
    repeat_acceptance: Optional[SuiteResult] = None
    failing_on_baseline: List[str] = field(default_factory=list)
    deterministic: Optional[bool] = None
    duration_s: float = 0.0
    commands: List[List[str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return _asdict(self)


@dataclass
class QualityScore:
    task_id: str
    total: float
    components: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    band: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return _asdict(self)
