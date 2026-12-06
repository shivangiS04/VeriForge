"""Pipeline orchestrator: ingest -> generate -> validate -> score -> vary -> package."""

from __future__ import annotations

import dataclasses
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import PROMPT_TEMPLATE_VERSION, __version__
from .ingest import ingest
from .models import Challenge, PatchOp, RepoContext
from .patching import patch_stats, render_diff
from .providers import get_provider, provider_status
from .recipes import all_recipes
from .scoring import score_challenge
from .validate import validate_challenge
from .variation import analyse_variation, deduplicate

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = REPO_ROOT / "runs"


def portable_path(path: str) -> str:
    """A path relative to the VeriForge checkout when it lives inside it.

    Stored artefacts are part of the submission, so they must not carry the author's
    home directory around. Paths outside the checkout stay absolute - there is nothing
    portable to say about them.
    """
    resolved = Path(path).expanduser().resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        return str(resolved)


def absolute_source(path: str) -> str:
    """Inverse of `portable_path`: resolve a stored source path for execution."""
    candidate = Path(path)
    return str(candidate if candidate.is_absolute() else (REPO_ROOT / candidate).resolve())
STAGES = [
    "ingest", "analyze", "generate_tasks", "reference_solutions",
    "acceptance_tests", "validate", "score", "variation", "package",
]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _env_fingerprint() -> Dict:
    try:
        pytest_version = subprocess.run(
            [sys.executable, "-m", "pytest", "--version"],
            capture_output=True, text=True, timeout=30,
        ).stdout.strip().splitlines()[0]
    except Exception:
        pytest_version = "unknown"
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "pytest": pytest_version,
        "veriforge": __version__,
        "prompt_template_version": PROMPT_TEMPLATE_VERSION,
    }


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=False, default=str))


def task_markdown(ch: Challenge) -> str:
    """Candidate-facing task statement. Contains no reference solution."""
    s = ch.spec

    def bullets(items: List[str]) -> str:
        return "\n".join(f"- {i}" for i in items) if items else "_none_"

    return f"""# {s.title}

| Field | Value |
| --- | --- |
| **Task ID** | `{s.task_id}` |
| **Category** | {s.category} |
| **Difficulty** | {s.difficulty} |
| **Estimated scope** | {s.estimated_scope} |
| **Relevant modules** | {", ".join(f"`{m}`" for m in s.relevant_modules)} |
| **Starting repository** | `{s.source_repository}` at commit `{s.source_git_commit or "n/a"}` |
| **Repository content hash** | `{s.source_content_hash}` |

## Problem

{s.problem_statement}

## Business context

{s.business_context}

## Current behaviour

{s.existing_behavior}

## Required behaviour

{s.expected_behavior}

## Functional requirements

{bullets(s.functional_requirements)}

## Non-functional requirements

{bullets(s.non_functional_requirements)}

## Acceptance criteria

{bullets(s.acceptance_criteria)}

## Constraints

{bullets(s.constraints)}

## Technical assumptions

{bullets(s.technical_assumptions)}

## How your work will be tested

{bullets(s.test_expectations)}

---
Grounded in: {", ".join(f"`{g}`" for g in s.grounded_symbols)}

_Prose source: {s.prose_source}. A hidden acceptance suite will be executed against your
patch; it asserts observable behaviour only._
"""


def run_pipeline(
    source: str,
    out_dir: Optional[str] = None,
    provider_name: str = "deterministic",
    model: Optional[str] = None,
    recipes: Optional[List[str]] = None,
    limit: Optional[int] = None,
    repeats: int = 2,
    timeout: int = 180,
    validate: bool = True,
    on_event: Optional[Callable[[Dict], None]] = None,
) -> Dict:
    """Execute the whole factory for one repository and persist every artefact."""
    started = time.time()
    emit = on_event or (lambda e: None)

    def stage(name: str, status: str, **extra):
        emit({"stage": name, "status": status, "at": _now(), **extra})

    # ---- 1. ingest + analyse ------------------------------------------
    stage("ingest", "running", source=source)
    ctx = ingest(source)
    stage("ingest", "done", summary=ctx.summary())
    stage("analyze", "done", modules=len(ctx.source_modules()),
          symbols=len(ctx.symbols()), routes=len(ctx.routes))

    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{ctx.content_hash[:8]}"
    run_dir = Path(out_dir) if out_dir else RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    provider = get_provider(provider_name, model)

    # ---- 2. bind recipes & generate specs -----------------------------
    stage("generate_tasks", "running")
    wanted = set(recipes) if recipes else None
    challenges: List[Challenge] = []
    rejected: List[Dict] = []
    for recipe in all_recipes():
        if wanted and recipe.recipe_id not in wanted:
            continue
        binding = recipe.bind(ctx)
        if binding is None:
            missing = recipe.missing_requirements(ctx)
            rejected.append({
                "recipe": recipe.recipe_id, "stage": "bind",
                "reason": "recipe did not match this repository's shape",
                "missing_requirements": missing or ["binding preconditions not satisfied"],
            })
            continue
        ch = recipe.build(ctx, binding)
        ch.spec.source_repository = ctx.name
        ch.spec.source_git_commit = ctx.git_commit
        ch.spec.source_content_hash = ctx.content_hash
        ch.spec = provider.refine_spec(ch.spec, ctx.summary())
        problems = _spec_quality_gate(ch)
        if problems:
            rejected.append({
                "recipe": recipe.recipe_id, "task_id": ch.spec.task_id,
                "stage": "spec_gate", "reason": "; ".join(problems),
            })
            continue
        ch.provenance.update({
            "repo_content_hash": ctx.content_hash,
            "repo_git_commit": ctx.git_commit,
            "provider": provider.describe(),
            "prompt_template_version": PROMPT_TEMPLATE_VERSION,
            "generated_at": _now(),
            "patch_stats": dict(zip(("files", "lines_added", "lines_removed"),
                                    patch_stats(ctx.root, ch.patch))),
        })
        challenges.append(ch)
        stage("generate_tasks", "progress", task_id=ch.spec.task_id, title=ch.spec.title)
        if limit and len(challenges) >= limit:
            break
    stage("generate_tasks", "done", generated=len(challenges), rejected=len(rejected))
    stage("reference_solutions", "done",
          patches=sum(len(c.patch) for c in challenges))
    stage("acceptance_tests", "done",
          tests=sum(len(c.tests.test_names) for c in challenges))

    # ---- 3. de-duplicate ----------------------------------------------
    challenges, dropped = deduplicate(challenges)
    for d in dropped:
        rejected.append({"task_id": d["task_id"], "stage": "dedupe",
                         "reason": f"near-duplicate of {d['b']} (combined similarity "
                                   f"{d['combined']})"})

    # ---- 4. validate ---------------------------------------------------
    results: Dict[str, Dict] = {}
    workdir = tempfile.mkdtemp(prefix="vf-run-")
    try:
        for ch in challenges:
            tid = ch.spec.task_id
            if validate:
                stage("validate", "running", task_id=tid)
                v = validate_challenge(ctx, ch, workdir=workdir, repeats=repeats, timeout=timeout)
                stage("validate", "done", task_id=tid, verdict=v.verdict,
                      baseline_failures=len(v.failing_on_baseline))
            else:
                v = None
            q = score_challenge(ch, ctx, v)
            results[tid] = {"challenge": ch, "validation": v, "quality": q}
            stage("score", "done", task_id=tid, score=q.total, band=q.band)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    # ---- 5. variation ---------------------------------------------------
    stage("variation", "running")
    variation = analyse_variation(challenges)
    variation["dropped_as_duplicates"] = dropped
    stage("variation", "done", mean_similarity=variation["mean_similarity"],
          categories=variation["distinct_categories"])

    # ---- 6. package -----------------------------------------------------
    stage("package", "running", out_dir=str(run_dir))
    index = []
    for tid, bundle in results.items():
        ch, v, q = bundle["challenge"], bundle["validation"], bundle["quality"]
        cdir = run_dir / "challenges" / tid
        # candidate-facing
        _write_json(cdir / "candidate" / "task.json", ch.spec.to_dict())
        (cdir / "candidate" / "TASK.md").write_text(task_markdown(ch))
        # reference + hidden tests (authorised view only)
        _write_json(cdir / "reference" / "patch.json",
                    [dataclasses.asdict(op) for op in ch.patch])
        (cdir / "reference" / "patch.diff").write_text(render_diff(ctx.root, ch.patch))
        test_path = cdir / "reference" / "tests" / Path(ch.tests.path).name
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(ch.tests.source)
        _write_json(cdir / "reference" / "tests_meta.json", {
            "install_path": ch.tests.path,
            "test_names": ch.tests.test_names,
            "scenario_kinds": ch.tests.scenario_kinds,
        })
        _write_json(cdir / "provenance.json", ch.provenance)
        if v:
            _write_json(cdir / "validation.json", v.to_dict())
        _write_json(cdir / "quality.json", q.to_dict())

        index.append({
            "task_id": tid,
            "title": ch.spec.title,
            "recipe": ch.recipe,
            "category": ch.spec.category,
            "difficulty": ch.spec.difficulty,
            "modules": ch.spec.relevant_modules,
            "test_count": len(ch.tests.test_names),
            "patch": ch.provenance["patch_stats"],
            "verdict": v.verdict if v else "NOT_VALIDATED",
            "baseline_failures": len(v.failing_on_baseline) if v else 0,
            "acceptance_passed": v.reference_acceptance.passed if (v and v.reference_acceptance) else 0,
            "acceptance_total": len(v.reference_acceptance.outcomes) if (v and v.reference_acceptance) else 0,
            "regression_passed": v.reference_regression.passed if (v and v.reference_regression) else 0,
            "deterministic": v.deterministic if v else None,
            "quality_score": q.total,
            "quality_band": q.band,
            "duration_s": v.duration_s if v else 0.0,
        })

    validated = [i for i in index if i["verdict"] == "VALIDATED"]
    manifest = {
        "run_id": run_id,
        "created_at": _now(),
        "veriforge_version": __version__,
        "source": {
            "requested": portable_path(source) if Path(source).exists() else source,
            "resolved_root": portable_path(ctx.root),
            "name": ctx.name,
            "content_hash": ctx.content_hash,
            "git_commit": ctx.git_commit,
            "git_dirty": ctx.git_dirty,
        },
        "configuration": {
            "provider": provider.describe(),
            "provider_status": provider_status(),
            "recipes_requested": sorted(wanted) if wanted else "all",
            "repeats": repeats,
            "timeout_s": timeout,
            "validation_enabled": validate,
            "limit": limit,
        },
        "environment": _env_fingerprint(),
        "repository": ctx.summary(),
        "totals": {
            "recipes_available": len(all_recipes()),
            "tasks_generated": len(index),
            "tasks_validated": len(validated),
            "tasks_rejected": len(rejected),
            "acceptance_test_functions": sum(i["test_count"] for i in index),
            "acceptance_test_cases": sum(i["acceptance_total"] for i in index),
            "baseline_failures_confirmed": sum(i["baseline_failures"] for i in index),
            "regression_tests_rerun": sum(i["regression_passed"] for i in index),
            "deterministic_repeats_matching": sum(1 for i in index if i["deterministic"]),
        },
        "challenges": index,
        "rejected": rejected,
        "variation": {k: v for k, v in variation.items() if k != "pairs"},
        "duration_s": round(time.time() - started, 2),
    }
    _write_json(run_dir / "manifest.json", manifest)
    _write_json(run_dir / "repo_context.json", {
        "summary": ctx.summary(),
        "modules": [dataclasses.asdict(m) for m in ctx.modules],
        "routes": [dataclasses.asdict(r) for r in ctx.routes],
        "dependencies": ctx.dependencies,
        "skipped": ctx.skipped,
    })
    _write_json(run_dir / "variation_report.json", variation)
    _write_json(run_dir / "validation_report.json", {
        "run_id": run_id,
        "generated_at": _now(),
        "totals": manifest["totals"],
        "per_task": {
            tid: bundle["validation"].to_dict()
            for tid, bundle in results.items() if bundle["validation"]
        },
    })
    from .report import write_markdown_report
    write_markdown_report(run_dir, manifest, variation, results)
    stage("package", "done", run_dir=str(run_dir), run_id=run_id)
    manifest["run_dir"] = str(run_dir)
    return manifest


def _spec_quality_gate(ch: Challenge) -> List[str]:
    """Reject incomplete or unimplementable specifications before validation."""
    s = ch.spec
    problems = []
    if len(s.problem_statement) < 150:
        problems.append("problem statement is too thin to be actionable")
    if len(s.acceptance_criteria) < 4:
        problems.append("fewer than 4 acceptance criteria")
    if len(s.functional_requirements) < 3:
        problems.append("fewer than 3 functional requirements")
    if not s.relevant_modules:
        problems.append("no relevant modules identified")
    if not ch.patch:
        problems.append("no reference patch emitted")
    if len(ch.tests.test_names) < 4:
        problems.append("fewer than 4 acceptance tests emitted")
    vague = [c for c in s.acceptance_criteria
             if len(c) < 25 or c.strip().lower() in {"it works", "works correctly"}]
    if vague:
        problems.append(f"{len(vague)} acceptance criteria are vague")
    leak_terms = ["def ", "return {", "self._", "import "]
    leaked = [t for t in leak_terms if t in s.problem_statement or t in s.expected_behavior]
    if leaked:
        problems.append(f"candidate-facing prose leaks implementation code ({leaked})")
    return problems
