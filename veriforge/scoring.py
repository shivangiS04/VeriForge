"""Challenge Quality and Scoring Engine.

The score describes the *artefact* - how complete, grounded, specific and well-scoped a
challenge is. It is deliberately kept separate from execution validation: a high score can
never promote a challenge whose tests did not actually distinguish baseline from reference.
`band` applies that gate explicitly.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from .models import Challenge, QualityScore, RepoContext, ValidationResult

WEIGHTS = {
    "requirement_completeness": 0.15,
    "repository_relevance": 0.15,
    "acceptance_criteria_clarity": 0.15,
    "test_quality": 0.15,
    "edge_case_coverage": 0.12,
    "difficulty_appropriateness": 0.10,
    "scope_feasibility": 0.10,
    "regression_safety": 0.08,
}

DIFFICULTY_LINE_BUDGET = {"easy": (5, 90), "medium": (10, 220), "hard": (25, 400)}
EDGE_KINDS = {"boundary", "invalid_input", "edge_case", "error_payload", "conflict",
              "side_effects", "mixed_input", "clamping", "invariant"}


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _requirement_completeness(ch: Challenge) -> Dict:
    s = ch.spec
    fields = {
        "problem_statement": len(s.problem_statement) > 180,
        "business_context": len(s.business_context) > 120,
        "existing_behavior": len(s.existing_behavior) > 80,
        "expected_behavior": len(s.expected_behavior) > 80,
        "functional_requirements": len(s.functional_requirements) >= 4,
        "acceptance_criteria": len(s.acceptance_criteria) >= 5,
        "constraints": len(s.constraints) >= 2,
        "relevant_modules": len(s.relevant_modules) >= 1,
        "test_expectations": len(s.test_expectations) >= 3,
        "technical_assumptions": len(s.technical_assumptions) >= 1,
        "estimated_scope": bool(s.estimated_scope),
        "non_functional_requirements": len(s.non_functional_requirements) >= 1,
    }
    present = sum(1 for v in fields.values() if v)
    missing = [k for k, v in fields.items() if not v]
    return {
        "score": present / len(fields),
        "reason": f"{present}/{len(fields)} specification sections are substantive"
                  + (f"; thin or missing: {', '.join(missing)}" if missing else ""),
        "source": "artifact",
    }


def _repository_relevance(ch: Challenge, ctx: RepoContext) -> Dict:
    mods = ch.spec.relevant_modules or []
    existing = [m for m in mods if (Path(ctx.root) / m).exists()]
    sym_total = len(ch.spec.grounded_symbols)
    sym_ok = 0
    for ref in ch.spec.grounded_symbols:
        path, _, sym = ref.partition("::")
        leaf = sym.split(".")[-1]
        text = ""
        p = Path(ctx.root) / path
        if p.exists():
            text = p.read_text(errors="replace")
        if leaf and re.search(rf"\b(def|class)\s+{re.escape(leaf)}\b", text):
            sym_ok += 1
    patch_paths = {op.path for op in ch.patch}
    patch_existing = [p for p in patch_paths if (Path(ctx.root) / p).exists()]
    parts = [
        len(existing) / len(mods) if mods else 0.0,
        sym_ok / sym_total if sym_total else 0.0,
        len(patch_existing) / len(patch_paths) if patch_paths else 0.0,
    ]
    return {
        "score": sum(parts) / len(parts),
        "reason": f"{len(existing)}/{len(mods)} cited modules exist, {sym_ok}/{sym_total} cited "
                  f"symbols are defined in them, {len(patch_existing)}/{len(patch_paths)} patch "
                  f"targets are existing files (the rest are new files)",
        "source": "artifact",
    }


def _acceptance_clarity(ch: Challenge) -> Dict:
    criteria = ch.spec.acceptance_criteria
    if not criteria:
        return {"score": 0.0, "reason": "no acceptance criteria", "source": "artifact"}
    measurable = [
        c for c in criteria
        if re.search(r"\d|==|HTTP|status|returns|raises|exactly|never|empty", c)
    ]
    vague = [c for c in criteria if re.search(r"\b(properly|correctly|appropriate|good|robust|as needed)\b", c, re.I)]
    count_score = min(1.0, len(criteria) / 10)
    measurable_score = len(measurable) / len(criteria)
    score = _clamp(0.45 * count_score + 0.55 * measurable_score - 0.2 * bool(vague))
    return {
        "score": score,
        "reason": f"{len(criteria)} acceptance criteria, {len(measurable)} contain a concrete, "
                  f"checkable assertion"
                  + (f"; {len(vague)} use vague wording" if vague else ""),
        "source": "artifact",
    }


def _test_quality(ch: Challenge, v: Optional[ValidationResult]) -> Dict:
    src = ch.tests.source
    n = len(ch.tests.test_names)
    asserts = len(re.findall(r"\bassert\b", src)) + len(re.findall(r"pytest\.raises", src))
    density = asserts / n if n else 0
    kinds = len(set(ch.tests.scenario_kinds))
    independent = 0.0 if re.search(r"\border\b|global ", src) else 1.0
    discrimination = 0.0
    if v and v.reference_acceptance and v.reference_acceptance.outcomes:
        discrimination = len(v.failing_on_baseline) / len(v.reference_acceptance.outcomes)
    score = _clamp(
        0.25 * min(1.0, n / 14)
        + 0.25 * min(1.0, density / 1.6)
        + 0.20 * min(1.0, kinds / 6)
        + 0.10 * independent
        + 0.20 * min(1.0, discrimination / 0.5)
    )
    return {
        "score": score,
        "reason": f"{n} tests, {asserts} assertions ({density:.1f} per test), {kinds} distinct "
                  f"scenario classes, {discrimination:.0%} of tests discriminate baseline from "
                  f"reference",
        "source": "artifact+execution",
    }


def _edge_case_coverage(ch: Challenge) -> Dict:
    kinds = set(ch.tests.scenario_kinds)
    hits = kinds & EDGE_KINDS
    src = ch.tests.source
    signals = {
        "parameterised negatives": "parametrize" in src,
        "exception expectations": "pytest.raises" in src,
        "boundary values": bool(re.search(r"(threshold|maximum|minimum|exactly|- 1\b|\+ 1\b)", src)),
        "empty/zero input": bool(re.search(r"(empty|== 0|\[\]|\"\")", src)),
        "invalid types": bool(re.search(r"(None|2\.5|\"2\"|True)", src)),
    }
    present = [k for k, v in signals.items() if v]
    score = _clamp(0.5 * min(1.0, len(hits) / 3) + 0.5 * (len(present) / len(signals)))
    return {
        "score": score,
        "reason": f"edge-case scenario classes: {', '.join(sorted(hits)) or 'none'}; "
                  f"test signals present: {', '.join(present) or 'none'}",
        "source": "artifact",
    }


def _difficulty_appropriateness(ch: Challenge, ctx: RepoContext) -> Dict:
    from .patching import patch_stats
    files, added, removed = patch_stats(ctx.root, ch.patch)
    changed = added + removed
    low, high = DIFFICULTY_LINE_BUDGET.get(ch.spec.difficulty, (5, 250))
    if low <= changed <= high:
        score = 1.0
        verdict = "within"
    else:
        over = changed / high if changed > high else low / max(changed, 1)
        score = _clamp(1.0 / over)
        verdict = "outside"
    files_ok = (files <= 2 if ch.spec.difficulty == "easy" else files <= 8)
    score = _clamp(score * (1.0 if files_ok else 0.7))
    return {
        "score": score,
        "reason": f"declared {ch.spec.difficulty}; reference patch changes {changed} lines across "
                  f"{files} file(s), {verdict} the {low}-{high} line budget for that difficulty",
        "source": "artifact",
    }


def _scope_feasibility(ch: Challenge, ctx: RepoContext) -> Dict:
    from .patching import patch_stats
    files, added, removed = patch_stats(ctx.root, ch.patch)
    new_files = sum(1 for op in ch.patch if op.op == "create")
    dep_free = not re.search(r"^\s*(import|from)\s+(requests|httpx|sqlalchemy|redis|celery)",
                             "\n".join(op.new + op.content for op in ch.patch), re.M)
    score = _clamp(
        0.4 * (1.0 if files <= 6 else 0.5)
        + 0.3 * (1.0 if added + removed <= 260 else 0.5)
        + 0.3 * (1.0 if dep_free else 0.0)
    )
    return {
        "score": score,
        "reason": f"{files} file(s) touched ({new_files} new), {added}+/{removed}- lines, "
                  f"{'no new third-party imports' if dep_free else 'introduces a new dependency'}",
        "source": "artifact",
    }


def _regression_safety(ch: Challenge, ctx: RepoContext, v: Optional[ValidationResult]) -> Dict:
    declared = set(ch.spec.relevant_modules)
    touched = {op.path for op in ch.patch if op.op != "create"}
    stray = sorted(touched - declared)
    has_suite = bool(ctx.test_paths)
    regr_pass = 0
    if v and v.reference_regression:
        regr_pass = v.reference_regression.passed
    score = _clamp(
        0.4 * (1.0 if not stray else 0.4)
        + 0.3 * (1.0 if has_suite else 0.0)
        + 0.3 * (1.0 if regr_pass > 0 else 0.0)
    )
    return {
        "score": score,
        "reason": f"{len(touched)} existing file(s) modified, "
                  f"{'all within the declared blast radius' if not stray else 'undeclared: ' + ', '.join(stray)}; "
                  f"{regr_pass} pre-existing tests re-run against the reference",
        "source": "artifact+execution",
    }


def score_challenge(
    ch: Challenge, ctx: RepoContext, validation: Optional[ValidationResult] = None
) -> QualityScore:
    components = {
        "requirement_completeness": _requirement_completeness(ch),
        "repository_relevance": _repository_relevance(ch, ctx),
        "acceptance_criteria_clarity": _acceptance_clarity(ch),
        "test_quality": _test_quality(ch, validation),
        "edge_case_coverage": _edge_case_coverage(ch),
        "difficulty_appropriateness": _difficulty_appropriateness(ch, ctx),
        "scope_feasibility": _scope_feasibility(ch, ctx),
        "regression_safety": _regression_safety(ch, ctx, validation),
    }
    total = 0.0
    for key, comp in components.items():
        comp["weight"] = WEIGHTS[key]
        comp["score"] = round(comp["score"], 4)
        comp["weighted"] = round(comp["score"] * WEIGHTS[key] * 100, 2)
        total += comp["weighted"]
    total = round(total, 2)

    verdict = validation.verdict if validation else "NOT_VALIDATED"
    if verdict != "VALIDATED":
        band = f"GATED - execution verdict {verdict}"
    elif total >= 85:
        band = "excellent"
    elif total >= 70:
        band = "good"
    elif total >= 55:
        band = "acceptable"
    else:
        band = "weak"
    return QualityScore(task_id=ch.spec.task_id, total=total, components=components, band=band)
