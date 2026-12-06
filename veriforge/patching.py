"""Deterministic, anchored patch application and unified-diff rendering."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import List, Tuple

from .models import PatchOp


class PatchError(RuntimeError):
    """Raised when a patch cannot be applied exactly as specified."""


def _resolve(root: Path, rel: str) -> Path:
    target = (root / rel).resolve()
    if not str(target).startswith(str(root.resolve())):
        raise PatchError(f"patch path escapes workspace: {rel}")
    return target


def dry_run(root: str, ops: List[PatchOp]) -> List[str]:
    """Check every anchor resolves exactly once. Returns problems (empty == applicable)."""
    rootp = Path(root)
    problems: List[str] = []
    virtual: dict = {}
    for i, op in enumerate(ops):
        target = _resolve(rootp, op.path)
        if op.op == "create":
            if target.exists() and op.path not in virtual:
                problems.append(f"op{i}: create target already exists: {op.path}")
            virtual[op.path] = op.content
            continue
        text = virtual.get(op.path)
        if text is None:
            if not target.exists():
                problems.append(f"op{i}: target missing: {op.path}")
                continue
            text = target.read_text()
        if op.op == "replace_once":
            count = text.count(op.old)
            if count != 1:
                problems.append(
                    f"op{i}: anchor occurs {count}x (expected 1) in {op.path}: {op.old[:60]!r}"
                )
                continue
            virtual[op.path] = text.replace(op.old, op.new, 1)
        elif op.op == "append":
            virtual[op.path] = text + op.new
        else:
            problems.append(f"op{i}: unknown op {op.op!r}")
    return problems


def apply_patch(root: str, ops: List[PatchOp]) -> List[str]:
    """Apply ops in order inside `root`. Raises PatchError on any mismatch."""
    problems = dry_run(root, ops)
    if problems:
        raise PatchError("; ".join(problems))
    rootp = Path(root)
    touched: List[str] = []
    for op in ops:
        target = _resolve(rootp, op.path)
        if op.op == "create":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(op.content)
        elif op.op == "replace_once":
            text = target.read_text()
            target.write_text(text.replace(op.old, op.new, 1))
        elif op.op == "append":
            target.write_text(target.read_text() + op.new)
        if op.path not in touched:
            touched.append(op.path)
    return touched


def render_diff(root: str, ops: List[PatchOp]) -> str:
    """Produce a git-style unified diff of what `ops` would do, without mutating `root`."""
    rootp = Path(root)
    before: dict = {}
    after: dict = {}
    order: List[str] = []
    for op in ops:
        if op.path not in order:
            order.append(op.path)
            existing = _resolve(rootp, op.path)
            before[op.path] = existing.read_text() if existing.exists() else ""
            after[op.path] = before[op.path]
        if op.op == "create":
            after[op.path] = op.content
        elif op.op == "replace_once":
            after[op.path] = after[op.path].replace(op.old, op.new, 1)
        elif op.op == "append":
            after[op.path] = after[op.path] + op.new

    chunks: List[str] = []
    for path in order:
        a = before[path].splitlines(keepends=True)
        b = after[path].splitlines(keepends=True)
        if a == b:
            continue
        is_new = not before[path]
        label_a = "/dev/null" if is_new else f"a/{path}"
        diff = difflib.unified_diff(a, b, fromfile=label_a, tofile=f"b/{path}", n=3)
        header = f"diff --git a/{path} b/{path}\n"
        if is_new:
            header += "new file mode 100644\n"
        body = "".join(diff)
        if body and not body.endswith("\n"):
            body += "\n\\ No newline at end of file\n"
        chunks.append(header + body)
    return "\n".join(chunks)


def patch_stats(root: str, ops: List[PatchOp]) -> Tuple[int, int, int]:
    """(files_touched, lines_added, lines_removed) for the rendered diff."""
    diff = render_diff(root, ops)
    added = sum(1 for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    files = len({op.path for op in ops})
    return files, added, removed
