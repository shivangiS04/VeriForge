"""Recipe framework.

A *recipe* is a parameterised, repository-shape-matched task generator. It inspects the
analysed `RepoContext`, binds itself to **real** symbols and **verified source anchors**,
and then emits a candidate-facing spec, an executable reference patch and an independent
acceptance-test module.

Binding is strict: if the anchors a recipe needs are not present verbatim in the target
repository, the recipe reports itself inapplicable rather than emitting a task that cannot
be validated.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..models import Challenge, GeneratedTests, PatchOp, RepoContext, TaskSpec


@dataclass
class Binding:
    """Concrete, verified attachment of a recipe to a repository."""

    key: str
    paths: Dict[str, str] = field(default_factory=dict)
    symbols: Dict[str, str] = field(default_factory=dict)
    facts: Dict[str, Any] = field(default_factory=dict)


class Recipe:
    recipe_id: str = "abstract"
    category: str = "feature_implementation"
    difficulty: str = "medium"
    title: str = "Untitled"
    scope: str = "~60 lines across 2 files"
    requires_frameworks: List[str] = []

    #: role -> filename suffix the recipe needs to find (declarative, for diagnostics)
    required_roles: Dict[str, str] = {}
    #: role -> source anchors that must each appear exactly once in that file
    required_anchors: Dict[str, Tuple[str, ...]] = {}

    # ---- binding ---------------------------------------------------------
    def bind(self, ctx: RepoContext) -> Optional[Binding]:
        raise NotImplementedError

    # ---- emission --------------------------------------------------------
    def spec(self, ctx: RepoContext, b: Binding, task_id: str) -> TaskSpec:
        raise NotImplementedError

    def patch(self, ctx: RepoContext, b: Binding) -> List[PatchOp]:
        raise NotImplementedError

    def tests(self, ctx: RepoContext, b: Binding, task_id: str) -> GeneratedTests:
        raise NotImplementedError

    # ---- helpers ---------------------------------------------------------
    @staticmethod
    def read(ctx: RepoContext, rel: str) -> Optional[str]:
        p = Path(ctx.root) / rel
        try:
            return p.read_text()
        except OSError:
            return None

    @classmethod
    def anchored(cls, ctx: RepoContext, rel: str, *anchors: str) -> bool:
        """True when `rel` exists and each anchor appears exactly once."""
        text = cls.read(ctx, rel)
        if text is None:
            return False
        return all(text.count(a) == 1 for a in anchors)

    def missing_requirements(self, ctx: RepoContext) -> List[str]:
        """Explain precisely why this recipe does not bind to `ctx`.

        Reliable rejection is more useful than a generated-but-invalid challenge, and a
        rejection is only useful if it says what was missing. Returns [] when every
        declared role and anchor is present.
        """
        problems: List[str] = []
        resolved: Dict[str, str] = {}
        for role, suffix in self.required_roles.items():
            found = next(
                (m.path for m in ctx.source_modules() if m.path.endswith(suffix)), None
            )
            if found is None:
                problems.append(f"no source module named '*{suffix}' ({role})")
            else:
                resolved[role] = found
        for role, anchors in self.required_anchors.items():
            path = resolved.get(role)
            if path is None:
                continue
            text = self.read(ctx, path)
            if text is None:
                problems.append(f"{path} could not be read ({role})")
                continue
            for anchor in anchors:
                count = text.count(anchor)
                if count != 1:
                    head = " ".join(anchor.strip().splitlines()[0].split())[:64]
                    problems.append(
                        f"{path}: anchor occurs {count}x (expected 1): '{head}...'"
                    )
        return problems

    def task_id(self, ctx: RepoContext) -> str:
        """Deterministic id from repo content hash + recipe id."""
        digest = hashlib.sha256(
            f"{ctx.content_hash}:{self.recipe_id}".encode()
        ).hexdigest()[:8]
        return f"VF-{self.recipe_id.upper().replace('_', '-')}-{digest}"

    def build(self, ctx: RepoContext, b: Binding) -> Challenge:
        tid = self.task_id(ctx)
        return Challenge(
            spec=self.spec(ctx, b, tid),
            recipe=self.recipe_id,
            patch=self.patch(ctx, b),
            tests=self.tests(ctx, b, tid),
            regression_paths=list(ctx.test_paths),
            provenance={"binding": {"key": b.key, "paths": b.paths, "symbols": b.symbols}},
        )


_REGISTRY: List[Recipe] = []


def register(recipe_cls):
    _REGISTRY.append(recipe_cls())
    return recipe_cls


def all_recipes() -> List[Recipe]:
    return list(_REGISTRY)


TEST_HEADER = '''"""VeriForge acceptance tests - {task_id}

GENERATED ARTEFACT. These tests are derived from the task's acceptance criteria and
exercise observable behaviour only (HTTP responses, returned values, persisted state).
They must FAIL on the unmodified repository and PASS on the reference implementation.

recipe: {recipe}
category: {category}
"""

'''
