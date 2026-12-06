"""Structured repository map of a Python package, built by static analysis only.

Nothing in the target repository is imported or executed. The map records the public
API (names re-exported by the package ``__init__``), every class with its bases, methods,
``__init__`` parameters and instance attributes, ParamType-style type hierarchies, test
conventions, documentation headings, changelog versions and build configuration. The
capability screen uses it for grounding ("does the integration point exist?") and for
novelty ("is this capability already implemented?").
"""

from __future__ import annotations

import ast
import re
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


@dataclass
class ClassInfo:
    qualname: str
    module: str
    lineno: int
    bases: List[str]
    methods: List[str]
    init_params: List[str]
    attributes: List[str]
    docstring: str = ""


@dataclass
class RepoMap:
    root: str
    package: str
    package_dir: str
    modules: Dict[str, Dict] = field(default_factory=dict)
    public_api: Dict[str, str] = field(default_factory=dict)        # name -> module
    classes: Dict[str, ClassInfo] = field(default_factory=dict)       # qualname -> info
    functions: Dict[str, Dict] = field(default_factory=dict)          # module.func -> info
    type_hierarchies: Dict[str, List[str]] = field(default_factory=dict)
    tests: Dict = field(default_factory=dict)
    docs: Dict = field(default_factory=dict)
    changelog: Dict = field(default_factory=dict)
    build: Dict = field(default_factory=dict)
    maintenance_notes: List[Dict] = field(default_factory=list)

    # ---- queries used by the capability screen ---------------------------
    def resolve(self, dotted: str) -> bool:
        """True if ``pkg.module.Class.method`` / ``pkg.module.func`` / ``pkg.module`` exists."""
        parts = dotted.split(".")
        if parts and parts[0] == self.package:
            parts = parts[1:]
        if not parts:
            return True
        if parts[0] == "__init__":
            return "__init__" in self.modules
        module = parts[0]
        if module not in self.modules:
            return False
        if len(parts) == 1:
            return True
        cls = self.classes.get(f"{module}.{parts[1]}")
        if cls is not None:
            if len(parts) == 2:
                return True
            return parts[2] in cls.methods or parts[2] in cls.attributes
        return len(parts) == 2 and f"{module}.{parts[1]}" in self.functions

    def api_identifiers(self) -> Dict[str, List[str]]:
        """Every identifier that constitutes API surface, with where it occurs."""
        found: Dict[str, List[str]] = {}

        def add(name: str, where: str) -> None:
            found.setdefault(name, []).append(where)

        for name, module in self.public_api.items():
            add(name, f"export {self.package}.{name} (from {module})")
        for q, c in self.classes.items():
            add(c.qualname.split(".")[-1], f"class {q}")
            for m in c.methods:
                add(m, f"method {q}.{m}")
            for p in c.init_params:
                add(p, f"parameter {q}.__init__({p}=...)")
            for a in c.attributes:
                add(a, f"attribute {q}.{a}")
        for q, f in self.functions.items():
            add(q.split(".")[-1], f"function {q}")
            for p in f.get("params", []):
                add(p, f"parameter {q}({p}=...)")
        return found

    def summary(self) -> Dict:
        return {
            "package": self.package,
            "modules": {m: {k: v for k, v in info.items() if k != "symbols"}
                        for m, info in self.modules.items()},
            "public_api_count": len(self.public_api),
            "class_count": len(self.classes),
            "function_count": len(self.functions),
            "type_hierarchies": self.type_hierarchies,
            "tests": {k: v for k, v in self.tests.items() if k != "files"},
            "docs": {"files": len(self.docs.get("files", [])),
                     "headings": len(self.docs.get("headings", []))},
            "changelog": self.changelog,
            "build": self.build,
            "maintenance_notes": len(self.maintenance_notes),
        }

    def to_dict(self) -> Dict:
        d = asdict(self)
        return d


# --------------------------------------------------------------------------- #
def _params(node: ast.FunctionDef) -> List[str]:
    a = node.args
    names = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    if a.vararg:
        names.append("*" + a.vararg.arg)
    if a.kwarg:
        names.append("**" + a.kwarg.arg)
    return [n for n in names if n not in ("self", "cls")]


def _self_attributes(node: ast.FunctionDef) -> Set[str]:
    out = set()
    for sub in ast.walk(node):
        targets = []
        if isinstance(sub, ast.Assign):
            targets = sub.targets
        elif isinstance(sub, (ast.AnnAssign, ast.AugAssign)):
            targets = [sub.target]
        for t in targets:
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                out.add(t.attr)
    return out


def _analyse_module(path: Path, module: str, repo: RepoMap) -> None:
    text = path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(text)
    info = {"path": str(path.relative_to(repo.root)), "loc": text.count("\n") + 1,
            "classes": 0, "functions": 0}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            info["classes"] += 1
            methods, attrs, init_params = [], set(), []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.append(item.name)
                    attrs |= _self_attributes(item)
                    if item.name == "__init__":
                        init_params = _params(item)
                elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    attrs.add(item.target.id)
                elif isinstance(item, ast.Assign):
                    attrs.update(t.id for t in item.targets if isinstance(t, ast.Name))
            repo.classes[f"{module}.{node.name}"] = ClassInfo(
                qualname=node.name, module=module, lineno=node.lineno,
                bases=[ast.unparse(b) for b in node.bases], methods=methods,
                init_params=init_params, attributes=sorted(attrs),
                docstring=(ast.get_docstring(node) or "")[:300])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["functions"] += 1
            repo.functions[f"{module}.{node.name}"] = {
                "module": module, "lineno": node.lineno, "params": _params(node),
                "decorators": [ast.unparse(d) for d in node.decorator_list],
            }
        elif isinstance(node, ast.ImportFrom) and module == "__init__" and node.level == 1:
            for alias in node.names:
                repo.public_api[alias.asname or alias.name] = node.module or ""
    for lineno, line in enumerate(text.splitlines(), 1):
        m = re.search(r"#\s*(TODO|FIXME|XXX|HACK)\b[:\s]*(.*)", line)
        if m:
            repo.maintenance_notes.append({"module": module, "path": info["path"],
                                           "lineno": lineno, "tag": m.group(1),
                                           "text": m.group(2).strip()[:200]})
    repo.modules[module] = info


def _hierarchies(repo: RepoMap) -> None:
    by_name = {c.qualname: q for q, c in repo.classes.items()}
    roots = {"ParamType", "Parameter", "Command", "Exception", "ClickException"}
    for root in sorted(roots):
        if root not in by_name and root != "Exception":
            continue
        members = []
        frontier = {root}
        changed = True
        while changed:
            changed = False
            for q, c in repo.classes.items():
                base_names = {b.split(".")[-1].split("[")[0] for b in c.bases}
                if c.qualname not in frontier and base_names & frontier:
                    frontier.add(c.qualname)
                    members.append(q)
                    changed = True
        if members:
            repo.type_hierarchies[root] = sorted(members)


def _tests(root: Path, tests_dir: str) -> Dict:
    tdir = root / tests_dir
    files = sorted(tdir.rglob("test_*.py")) if tdir.exists() else []
    counter = Counter()
    per_file = {}
    fixtures = set()
    for f in files:
        try:
            tree = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        n = sum(1 for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_"))
        per_file[str(f.relative_to(root))] = n
        src = f.read_text(encoding="utf-8", errors="replace")
        counter["uses_CliRunner"] += src.count("CliRunner") > 0
        counter["uses_runner_fixture"] += "(runner" in src or ", runner" in src
        counter["uses_isolated_filesystem"] += "isolated_filesystem" in src
        counter["uses_tmp_path"] += "tmp_path" in src
    conftest = tdir / "conftest.py"
    if conftest.exists():
        for node in ast.walk(ast.parse(conftest.read_text())):
            if isinstance(node, ast.FunctionDef) and any(
                    "fixture" in ast.unparse(d) for d in node.decorator_list):
                fixtures.add(node.name)
    return {"framework": "pytest" if files else None, "file_count": len(files),
            "test_function_count": sum(per_file.values()), "files": per_file,
            "fixtures": sorted(fixtures), "conventions": dict(counter)}


def _docs(root: Path) -> Dict:
    files = sorted(list((root / "docs").rglob("*.md")) + list((root / "docs").rglob("*.rst"))) \
        if (root / "docs").exists() else []
    headings = []
    for f in files:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("#"):
                headings.append({"file": str(f.relative_to(root)), "heading": line.lstrip("# ").strip()})
    return {"files": [str(f.relative_to(root)) for f in files], "headings": headings}


def _changelog(root: Path) -> Dict:
    for name in ("CHANGES.rst", "CHANGELOG.md", "CHANGES.md", "CHANGELOG.rst"):
        p = root / name
        if p.exists():
            versions = re.findall(r"^Version (\S+)", p.read_text(encoding="utf-8"), re.M)
            return {"file": name, "latest_versions": versions[:5],
                    "entries": len(re.findall(r"^-   ", p.read_text(encoding="utf-8"), re.M))}
    return {}


def _build(root: Path) -> Dict:
    p = root / "pyproject.toml"
    if not p.exists() or tomllib is None:
        return {}
    data = tomllib.loads(p.read_text())
    project = data.get("project", {})
    pytest_cfg = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
    return {
        "name": project.get("name"), "version": project.get("version"),
        "requires_python": project.get("requires-python"),
        "dependencies": project.get("dependencies", []),
        "build_backend": data.get("build-system", {}).get("build-backend"),
        "build_requires": data.get("build-system", {}).get("requires", []),
        "pytest": {"testpaths": pytest_cfg.get("testpaths"),
                   "addopts": pytest_cfg.get("addopts"),
                   "filterwarnings": pytest_cfg.get("filterwarnings")},
    }


def build_repo_map(root: str, package_dir: str, tests_dir: str = "tests") -> RepoMap:
    rootp = Path(root)
    pkg = rootp / package_dir
    repo = RepoMap(root=str(rootp), package=pkg.name, package_dir=package_dir)
    for path in sorted(pkg.glob("*.py")):
        _analyse_module(path, path.stem, repo)
    _hierarchies(repo)
    repo.tests = _tests(rootp, tests_dir)
    repo.docs = _docs(rootp)
    repo.changelog = _changelog(rootp)
    repo.build = _build(rootp)
    return repo


# --------------------------------------------------------------------------- #
# text evidence (docs, changelog, tests) and upstream comparison
# --------------------------------------------------------------------------- #
def text_mentions(root: str, phrases: Iterable[str], subdirs=("docs", "tests"),
                  files=("CHANGES.rst",)) -> Dict[str, List[str]]:
    rootp = Path(root)
    hits: Dict[str, List[str]] = {}
    targets: List[Path] = []
    for d in subdirs:
        if (rootp / d).exists():
            targets += [p for p in (rootp / d).rglob("*") if p.suffix in (".md", ".rst", ".py")]
    targets += [rootp / f for f in files if (rootp / f).exists()]
    for phrase in phrases:
        pattern = re.compile(re.escape(phrase), re.IGNORECASE)
        for p in targets:
            text = p.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines(), 1):
                if pattern.search(line):
                    hits.setdefault(phrase, []).append(f"{p.relative_to(rootp)}:{lineno}")
                    break
    return hits


def upstream_api_identifiers(checkout: str, ref: str, package_dir: str) -> Optional[Set[str]]:
    """API identifiers of ``ref`` (e.g. upstream main), read via ``git show`` without checkout."""
    ls = subprocess.run(["git", "-C", checkout, "ls-tree", "--name-only", f"{ref}:{package_dir}"],
                        capture_output=True, text=True)
    if ls.returncode != 0:
        return None
    names: Set[str] = set()
    for fname in ls.stdout.split():
        if not fname.endswith(".py"):
            continue
        show = subprocess.run(["git", "-C", checkout, "show", f"{ref}:{package_dir}/{fname}"],
                              capture_output=True, text=True)
        try:
            tree = ast.parse(show.stdout)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(node.name)
                if not isinstance(node, ast.ClassDef):
                    names.update(_params(node))
                    names |= _self_attributes(node)
            elif isinstance(node, ast.alias):
                names.add(node.asname or node.name)
    return names
