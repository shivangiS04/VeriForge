"""Recipe library: grounding, applicability and artefact well-formedness."""
import ast

import pytest

from veriforge.generate import _spec_quality_gate, task_markdown
from veriforge.models import CATEGORIES, DIFFICULTIES
from veriforge.patching import dry_run


def _built(ctx, recipes):
    out = []
    for r in recipes:
        b = r.bind(ctx)
        if b:
            out.append((r, r.build(ctx, b)))
    return out


def test_every_recipe_binds_to_the_fixture(ctx, recipes):
    unbound = [r.recipe_id for r in recipes if r.bind(ctx) is None]
    assert unbound == []


def test_recipes_do_not_bind_to_an_unrelated_repository(tmp_path, recipes):
    from veriforge.ingest import ingest
    (tmp_path / "solo.py").write_text("def hello():\n    return 'hi'\n")
    (tmp_path / "requirements.txt").write_text("rich\n")
    other = ingest(str(tmp_path))
    assert [r.recipe_id for r in recipes if r.bind(other)] == []


def test_every_reference_patch_applies_cleanly(ctx, recipes):
    for r, ch in _built(ctx, recipes):
        assert dry_run(ctx.root, ch.patch) == [], r.recipe_id


def test_generated_tests_are_valid_python(ctx, recipes):
    for r, ch in _built(ctx, recipes):
        ast.parse(ch.tests.source)


def test_generated_tests_declare_the_functions_they_list(ctx, recipes):
    for r, ch in _built(ctx, recipes):
        tree = ast.parse(ch.tests.source)
        defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        assert set(ch.tests.test_names) <= defined, r.recipe_id
        assert len(ch.tests.test_names) >= 10, r.recipe_id


def test_specs_pass_the_quality_gate(ctx, recipes):
    for r, ch in _built(ctx, recipes):
        assert _spec_quality_gate(ch) == [], r.recipe_id


def test_categories_and_difficulties_are_from_the_taxonomy(ctx, recipes):
    for r, ch in _built(ctx, recipes):
        assert ch.spec.category in CATEGORIES
        assert ch.spec.difficulty in DIFFICULTIES


def test_task_ids_are_unique_and_deterministic(ctx, recipes):
    first = [r.task_id(ctx) for r in recipes]
    assert len(set(first)) == len(first)
    assert first == [r.task_id(ctx) for r in recipes]


def test_specs_cite_only_files_that_exist(ctx, recipes):
    from pathlib import Path
    for r, ch in _built(ctx, recipes):
        for module in ch.spec.relevant_modules:
            assert (Path(ctx.root) / module).exists(), f"{r.recipe_id}: {module}"


def test_grounded_symbols_exist_in_the_repository(ctx, recipes):
    import re
    from pathlib import Path
    for r, ch in _built(ctx, recipes):
        for ref in ch.spec.grounded_symbols:
            path, _, sym = ref.partition("::")
            text = (Path(ctx.root) / path).read_text()
            leaf = sym.split(".")[-1]
            assert re.search(rf"\b(def|class)\s+{re.escape(leaf)}\b", text), ref


def test_candidate_task_never_leaks_the_reference_solution(ctx, recipes):
    for r, ch in _built(ctx, recipes):
        md = task_markdown(ch)
        for op in ch.patch:
            body = op.content or op.new
            for line in body.splitlines():
                line = line.strip()
                if len(line) > 45 and not line.startswith("#"):
                    assert line not in md, f"{r.recipe_id} leaks: {line[:60]}"


def test_recipes_cover_several_categories_and_difficulties(ctx, recipes):
    built = _built(ctx, recipes)
    assert len({ch.spec.category for _, ch in built}) >= 5
    assert len({ch.spec.difficulty for _, ch in built}) >= 3


def test_diagnostics_agree_with_binding(ctx, recipes):
    """`missing_requirements` must be empty exactly when the recipe binds.

    This keeps the declarative diagnostics from drifting away from the real `bind`
    logic, which is what makes a rejection trustworthy.
    """
    for r in recipes:
        bound = r.bind(ctx) is not None
        missing = r.missing_requirements(ctx)
        assert bound == (not missing), f"{r.recipe_id}: bound={bound} missing={missing}"


def test_every_recipe_declares_its_requirements(recipes):
    for r in recipes:
        assert r.required_roles, f"{r.recipe_id} declares no required roles"
        assert r.required_anchors, f"{r.recipe_id} declares no required anchors"
        assert set(r.required_anchors) <= set(r.required_roles), r.recipe_id


def test_unrelated_repository_gets_explicit_reasons(tmp_path, recipes):
    """Reliable rejection beats an invalid challenge - and must say what is missing."""
    from veriforge.ingest import ingest
    (tmp_path / "solo.py").write_text("def hello():\n    return 'hi'\n")
    other = ingest(str(tmp_path))
    for r in recipes:
        assert r.bind(other) is None
        problems = r.missing_requirements(other)
        assert problems, r.recipe_id
        assert all(isinstance(p, str) and len(p) > 10 for p in problems)


def test_anchor_drift_is_reported_against_the_right_file(ctx, recipes, tmp_path):
    """A reworded docstring inside an anchored region must name the file and the anchor."""
    import shutil
    from veriforge.ingest import ingest
    clone = tmp_path / "repo"
    shutil.copytree(ctx.root, clone, ignore=shutil.ignore_patterns(
        "__pycache__", ".pytest_cache"))
    target = clone / "shopcart" / "inventory.py"
    text = target.read_text()
    needle = "The check compares the requested quantity against on-hand stock."
    assert needle in text
    target.write_text(text.replace(needle, "Compares the request against stock on hand."))
    perturbed = ingest(str(clone))
    oversell = next(r for r in recipes if r.recipe_id == "inventory_oversell")
    assert oversell.bind(perturbed) is None
    problems = oversell.missing_requirements(perturbed)
    assert any("inventory.py" in p and "anchor occurs 0x" in p for p in problems), problems
    # the other recipes are unaffected: degradation is per-recipe, not all-or-nothing
    still = [r.recipe_id for r in recipes if r.bind(perturbed)]
    assert len(still) == 5


def test_each_recipe_touches_a_distinct_entry_point(ctx, recipes):
    keys = [r.bind(ctx).key for r in recipes if r.bind(ctx)]
    assert len(set(keys)) >= 5
