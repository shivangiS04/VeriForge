"""AST-based analysis of a single Python module.

Extracts functions, classes, methods, HTTP routes, imports and call edges without
importing or executing the target code.
"""

from __future__ import annotations

import ast
import hashlib
import re
from typing import List, Optional

from ..models import ModuleInfo, Symbol

HTTP_VERBS = {"get", "post", "put", "patch", "delete", "head", "options"}
TEST_PATH_RE = re.compile(r"(^|/)(tests?|spec)(/|$)|(test_|_test\.py$|\.spec\.|\.test\.)")


def _decorator_text(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - very old grammars
        return ""


def _signature(node) -> str:
    try:
        args = ast.unparse(node.args)
    except Exception:
        args = "..."
    return f"{node.name}({args})"


def _route_from_decorator(text: str) -> Optional[tuple]:
    """Recognise Flask/FastAPI style route decorators."""
    m = re.match(r"^[\w\.]*\.(%s)\(\s*['\"]([^'\"]+)['\"]" % "|".join(HTTP_VERBS), text)
    if m:
        return m.group(1).upper(), m.group(2)
    m = re.match(r"^[\w\.]*\.route\(\s*['\"]([^'\"]+)['\"](.*)$", text, re.S)
    if m:
        path = m.group(1)
        rest = m.group(2)
        verbs = re.findall(r"['\"](GET|POST|PUT|PATCH|DELETE)['\"]", rest.upper())
        return (verbs[0] if verbs else "GET"), path
    return None


class _Visitor(ast.NodeVisitor):
    def __init__(self, path: str):
        self.path = path
        self.symbols: List[Symbol] = []
        self.imports: List[str] = []
        self._class_stack: List[str] = []

    # imports -------------------------------------------------------------
    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        module = ("." * (node.level or 0)) + (node.module or "")
        for alias in node.names:
            self.imports.append(f"{module}.{alias.name}" if module else alias.name)
        self.generic_visit(node)

    # classes / functions --------------------------------------------------
    def visit_ClassDef(self, node: ast.ClassDef):
        self.symbols.append(Symbol(
            name=node.name, kind="class", path=self.path, lineno=node.lineno,
            end_lineno=getattr(node, "end_lineno", node.lineno),
            signature=f"class {node.name}({', '.join(_decorator_text(b) for b in node.bases)})",
            docstring=(ast.get_docstring(node) or "").strip(),
            decorators=[_decorator_text(d) for d in node.decorator_list],
        ))
        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def _function(self, node):
        decorators = [_decorator_text(d) for d in node.decorator_list]
        parent = self._class_stack[-1] if self._class_stack else None
        calls = sorted({
            (ast.unparse(n.func) if isinstance(n, ast.Call) else "")
            for n in ast.walk(node) if isinstance(n, ast.Call)
        } - {""})
        kind = "method" if parent else "function"
        http_method = http_path = None
        for dec in decorators:
            found = _route_from_decorator(dec)
            if found:
                kind = "route"
                http_method, http_path = found
                break
        self.symbols.append(Symbol(
            name=node.name, kind=kind, path=self.path, lineno=node.lineno,
            end_lineno=getattr(node, "end_lineno", node.lineno),
            signature=_signature(node),
            docstring=(ast.get_docstring(node) or "").strip(),
            parent=parent, decorators=decorators,
            http_method=http_method, http_path=http_path,
            calls=calls[:40],
        ))
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        self._function(node)


def analyze_python_module(rel_path: str, text: str) -> ModuleInfo:
    info = ModuleInfo(
        path=rel_path,
        language="Python",
        loc=text.count("\n") + 1,
        sha256=hashlib.sha256(text.encode(errors="replace")).hexdigest(),
        is_test=bool(TEST_PATH_RE.search(rel_path)),
    )
    try:
        tree = ast.parse(text)
    except SyntaxError:
        info.imports = []
        return info
    visitor = _Visitor(rel_path)
    visitor.visit(tree)
    info.symbols = visitor.symbols
    info.imports = sorted(set(visitor.imports))
    return info
