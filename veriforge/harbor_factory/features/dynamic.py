"""Recipes synthesized by a model at run time.

A model's JSON reply (``AnthropicProvider.synthesize_feature``) is turned into an ordinary
:class:`FeatureRecipe`. Nothing about it is trusted: the edits must bind exactly once to
the baseline source, every hidden test must fail on the baseline and pass with the edits,
no upstream test may regress, and the mutants must be detected, exactly like a hand-written
recipe. Structural problems are reported as :class:`SynthesisError` before execution.
"""

from __future__ import annotations

import ast
import re
from typing import Dict, List

from ...models import PatchOp
from .base import FeatureRecipe, InstructionSpec, Mutant

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{2,40}$")


class SynthesisError(ValueError):
    pass


def _edits(raw, where: str, package_dir: str) -> List[PatchOp]:
    if not isinstance(raw, list) or not raw:
        raise SynthesisError(f"{where}: edits must be a non-empty list")
    ops = []
    for e in raw:
        path, old, new = e.get("path"), e.get("old"), e.get("new")
        if not (isinstance(path, str) and isinstance(old, str) and isinstance(new, str) and old):
            raise SynthesisError(f"{where}: every edit needs string path/old/new")
        if not path.startswith(package_dir + "/") or ".." in path.split("/"):
            raise SynthesisError(f"{where}: edit outside {package_dir}/: {path}")
        ops.append(PatchOp(op="replace_once", path=path, old=old, new=new))
    return ops


class DynamicRecipe(FeatureRecipe):
    def __init__(self, data: Dict, *, recipe_id: str, package_dir: str, source: str):
        try:
            self.recipe_id = recipe_id
            self.slug = str(data["slug"])
            self.title = str(data["title"])[:120]
            self.summary = str(data["summary"])[:300]
            self.category = str(data.get("category", "feature"))
            self.difficulty = str(data.get("difficulty", "medium"))
            self.keywords = [str(k) for k in data.get("keywords", [])][:8]
            self.new_api = [str(k) for k in data.get("new_api", [])]
            self.integration_points = [str(k) for k in data.get("integration_points", [])]
            self.interaction_kinds = [str(k) for k in data.get("interaction_kinds", [])]
            self._ops = _edits(data["edits"], "edits", package_dir)
            self._tests = str(data["test_source"])
            ins = data["instruction"]
            self._instruction = InstructionSpec(
                objective=str(ins["objective"]), context=str(ins["context"]),
                current_behaviour=str(ins["current_behaviour"]),
                requirements=[str(x) for x in ins["requirements"]],
                expected_behaviour=str(ins["expected_behaviour"]),
                acceptance_criteria=[str(x) for x in ins["acceptance_criteria"]],
                constraints=[str(x) for x in ins.get("constraints", [])],
                compatibility=[str(x) for x in ins.get("compatibility", [])])
            self._mutants = [Mutant(str(m["mutant_id"]), str(m.get("description", "")),
                                    _edits(m["edits"], f"mutant {m.get('mutant_id')}", package_dir))
                             for m in data.get("mutants", [])]
        except (KeyError, TypeError, AttributeError) as exc:
            raise SynthesisError(f"malformed synthesis reply: {exc!r}") from exc
        if not SLUG_RE.match(self.slug):
            raise SynthesisError(f"invalid slug {self.slug!r}")
        try:
            ast.parse(self._tests)
        except SyntaxError as exc:
            raise SynthesisError(f"test_source does not parse: {exc}") from exc
        self.source = source

    def patch(self) -> List[PatchOp]:
        return list(self._ops)

    def instruction(self) -> InstructionSpec:
        return self._instruction

    def test_source(self) -> str:
        return self._tests

    def mutants(self) -> List[Mutant]:
        return list(self._mutants)
