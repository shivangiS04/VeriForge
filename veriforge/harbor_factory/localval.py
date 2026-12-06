"""Container-isolated local validation of one feature task.

Every step runs inside the task's own Docker image (built from the task's
``environment/Dockerfile``) with networking disabled. Candidate source trees are mounted
read-only at ``/app/src`` and graded by the task's own verifier (``grade.py``), exactly as
Harbor's separate verifier container will grade them. Steps:

1. select pass_to_pass candidates statically (AST identifiers of the changed symbols
   plus the target's invariant tests), then keep only node ids that pass both on the
   baseline and with the reference implementation;
2. collect fail_to_pass node ids: every feature test must fail on the baseline and pass
   with the reference (a feature test that passes on the baseline rejects the task);
3. grade the baseline (expect reward 0.0) and the reference (expect 1.0), twice for the
   reference to check determinism;
4. mutation testing: grade each semantic mutant and each single-edit ablation of the
   reference; a mutant is *killed* when its reward is below 1.0.

This is VeriForge's own evidence. It is reported separately from Harbor's nop/oracle
runs and never substituted for them.
"""

from __future__ import annotations

import ast
import json
import shlex
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ..models import PatchOp
from ..patching import PatchError, apply_patch, dry_run
from . import container
from .baseline import TargetConfig
from .features.base import FeatureRecipe, Mutant

ASSETS = Path(__file__).resolve().parent / "assets"


class ValidationError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# source trees
# --------------------------------------------------------------------------- #
def export_tree(checkout: Path, commit: str, dest: Path) -> Path:
    """A pristine copy of ``commit`` (no .git), via ``git archive``."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    archive = subprocess.run(["git", "-C", str(checkout), "archive", "--format=tar", commit],
                             capture_output=True, check=True, timeout=600)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive.stdout, check=True,
                   timeout=600)
    return dest


def apply_ops(tree: Path, ops: Sequence[PatchOp]) -> None:
    problems = dry_run(str(tree), list(ops))
    if problems:
        raise PatchError("; ".join(problems))
    apply_patch(str(tree), list(ops))


def git_diff(work: Path, baseline_name: str, changed_name: str, paths: Sequence[str]) -> str:
    """A ``git apply``-compatible patch between two sibling trees under ``work``."""
    chunks = []
    for rel in paths:
        proc = subprocess.run(
            ["git", "diff", "--no-index", "--no-color", f"{baseline_name}/{rel}",
             f"{changed_name}/{rel}"],
            cwd=work, capture_output=True, text=True, timeout=120,
        )
        if proc.returncode not in (0, 1):
            raise ValidationError(f"git diff failed for {rel}: {proc.stderr}")
        chunks.append(proc.stdout.replace(f"a/{baseline_name}/{rel}", f"a/{rel}")
                      .replace(f"b/{changed_name}/{rel}", f"b/{rel}"))
    return "".join(chunks)


# --------------------------------------------------------------------------- #
# static selection of regression candidates
# --------------------------------------------------------------------------- #
def _symbol_sources(path: Path) -> Dict[str, str]:
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return {}
    text = path.read_text()
    out: Dict[str, str] = {}

    def visit(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}{child.name}"
                out[name] = ast.get_source_segment(text, child) or ""
                if isinstance(child, ast.ClassDef):
                    visit(child, prefix=f"{name}.")
    visit(tree)
    return out


def changed_symbols(baseline_tree: Path, reference_tree: Path, paths: Sequence[str]) -> Dict:
    """Functions/classes added or modified by the reference patch, per file."""
    result = {}
    for rel in paths:
        before = _symbol_sources(baseline_tree / rel)
        after = _symbol_sources(reference_tree / rel)
        result[rel] = {
            "added": sorted(set(after) - set(before)),
            "modified": sorted(n for n in set(after) & set(before) if after[n] != before[n]),
        }
    return result


def _identifiers(path: Path) -> Set[str]:
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return set()
    names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.alias):
            names.update(node.name.split("."))
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.update(node.module.split("."))
    return names


def select_regression_files(cfg: TargetConfig, baseline_tree: Path,
                            changes: Dict) -> Tuple[List[str], Dict[str, List[str]]]:
    """Upstream test files that reference a changed symbol, module, or are invariants."""
    probes: Set[str] = set()
    for rel, delta in changes.items():
        probes.add(Path(rel).stem)                     # e.g. "core", "types"
        for qual in delta["added"] + delta["modified"]:
            for part in qual.split("."):
                if part.startswith("__") or part.startswith("_"):
                    continue
                probes.add(part)
                probes.add(part.lower())                   # Command -> @click.command
    probes.discard("__init__")
    tests_root = baseline_tree / cfg.tests_dir
    rationale: Dict[str, List[str]] = {}
    for path in sorted(tests_root.rglob("test_*.py")):
        rel = str(path.relative_to(baseline_tree))
        hits = sorted(probes & _identifiers(path))
        if hits:
            rationale[rel] = hits[:12]
    for rel in cfg.invariant_tests:
        rationale.setdefault(rel, ["<invariant>"])
        if rationale[rel] != ["<invariant>"] and "<invariant>" not in rationale[rel]:
            rationale[rel] = ["<invariant>"] + rationale[rel]
    return sorted(rationale), rationale


# --------------------------------------------------------------------------- #
# container execution
# --------------------------------------------------------------------------- #
@dataclass
class GradeResult:
    label: str
    reward: Optional[float]
    exit_code: int
    duration_s: float
    results: Dict = field(default_factory=dict)
    stdout_tail: str = ""

    def outcome_map(self, manifest: str) -> Dict[str, str]:
        return dict(self.results.get(manifest, {}).get("outcomes", {}))


def run_pytest_report(cfg: TargetConfig, image: str, src_tree: Path, tests_dir: Path,
                      targets: Sequence[str], scratch: Path, extra_files: Dict[str, Path] = {},
                      timeout: int = 1800) -> Dict:
    """Run pytest on ``targets`` inside the image and return the vf_report JSON."""
    scratch.mkdir(parents=True, exist_ok=True)
    plugin_dir = scratch / "plugin"
    plugin_dir.mkdir(exist_ok=True)
    shutil.copy(ASSETS / "vf_report.py", plugin_dir / "vf_report.py")
    out_dir = scratch / "out"
    out_dir.mkdir(exist_ok=True)
    workdir = cfg.runtime["workdir"]
    mounts = [(str(src_tree / "src"), f"{workdir}/src", "ro"),
              (str(plugin_dir), "/veriforge-plugin", "ro"),
              (str(out_dir), "/veriforge-out", "rw")]
    install = []
    for rel, host in extra_files.items():
        mounts.append((str(host), f"/veriforge-extra/{Path(rel).name}", "ro"))
        install.append("cp " + shlex.quote(f"/veriforge-extra/{Path(rel).name}") + " "
                       + shlex.quote(f"{workdir}/{rel}"))
    script = " && ".join(install + [
        "PYTHONPATH=/veriforge-plugin VF_REPORT_PATH=/veriforge-out/report.json "
        "python -m pytest -p vf_report -p no:cacheprovider --continue-on-collection-errors "
        "-q --color=no " + " ".join(shlex.quote(t) for t in targets)
        + " > /veriforge-out/pytest.log 2>&1; true"])
    proc = container.run(image, ["sh", "-c", script], mounts=mounts, workdir=workdir,
                         timeout=timeout)
    report_path = out_dir / "report.json"
    if not report_path.exists():
        log = (out_dir / "pytest.log").read_text() if (out_dir / "pytest.log").exists() else ""
        raise ValidationError(f"pytest produced no report: {proc.stderr[-800:]} {log[-800:]}")
    return json.loads(report_path.read_text())


def grade(cfg: TargetConfig, image: str, src_tree: Path, task_tests_dir: Path,
          scratch: Path, label: str, timeout: int = 1800) -> GradeResult:
    """Run the task's own verifier (tests/test.sh) against ``src_tree`` in the image."""
    logs = scratch / label
    if Path(src_tree).resolve() == logs.resolve() or logs.resolve() in Path(src_tree).resolve().parents:
        raise ValidationError(f"grade log directory {logs} would overwrite the graded tree")
    if logs.exists():
        shutil.rmtree(logs)
    logs.mkdir(parents=True)
    workdir = cfg.runtime["workdir"]
    started = time.time()
    proc = container.run(
        image, ["bash", "/tests/test.sh"],
        mounts=[(str(src_tree / "src"), f"{workdir}/src", "ro"),
                (str(task_tests_dir), "/tests", "ro"),
                (str(logs), "/logs/verifier", "rw")],
        timeout=timeout,
    )
    duration = round(time.time() - started, 2)
    reward_file = logs / "reward.txt"
    reward = float(reward_file.read_text()) if reward_file.exists() else None
    results_file = logs / "results.json"
    results = json.loads(results_file.read_text()) if results_file.exists() else {}
    return GradeResult(label=label, reward=reward, exit_code=proc.returncode,
                       duration_s=duration, results=results,
                       stdout_tail=(proc.stdout + proc.stderr)[-1500:])


# --------------------------------------------------------------------------- #
# orchestration for one task
# --------------------------------------------------------------------------- #
def prepare_manifests(cfg: TargetConfig, recipe: FeatureRecipe, image: str, checkout: Path,
                      work: Path) -> Dict:
    """Build baseline/reference trees, the reference patch and both manifests."""
    baseline_tree = export_tree(checkout, cfg.base_commit, work / "baseline")
    reference_tree = export_tree(checkout, cfg.base_commit, work / "reference")
    apply_ops(reference_tree, recipe.patch())
    files = recipe.touched_files()
    patch_text = git_diff(work, "baseline", "reference", files)
    if not patch_text.strip():
        raise ValidationError("reference patch is empty")

    # Re-derive the reference tree from the textual patch, so the patch file itself is
    # what gets validated (not the in-memory edit operations).
    patched_tree = export_tree(checkout, cfg.base_commit, work / "reference-from-patch")
    # Its own repository, so `git apply` resolves paths against this tree even when the
    # workspace lives inside another git checkout (git silently skips paths outside the
    # current subdirectory otherwise), mirroring /app inside the task container.
    subprocess.run(["git", "init", "--quiet"], cwd=patched_tree, check=True)
    (work / "reference.patch").write_text(patch_text)
    proc = subprocess.run(["git", "apply", "--check", str(work / "reference.patch")],
                          cwd=patched_tree, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ValidationError(f"reference.patch does not apply cleanly: {proc.stderr}")
    subprocess.run(["git", "apply", str(work / "reference.patch")], cwd=patched_tree,
                   check=True, capture_output=True)
    for rel in files:
        if (patched_tree / rel).read_text() != (reference_tree / rel).read_text():
            raise ValidationError(f"reference.patch does not reproduce {rel}")

    changes = changed_symbols(baseline_tree, patched_tree, files)
    candidate_files, rationale = select_regression_files(cfg, baseline_tree, changes)

    feature_rel = f"{cfg.tests_dir}/{recipe.test_file}"
    feature_host = work / recipe.test_file
    feature_host.write_text(recipe.test_source())

    # baseline and reference runs of candidate regression files + the feature module
    reports = {}
    for label, tree in (("baseline", baseline_tree), ("reference", patched_tree)):
        reports[label] = run_pytest_report(
            cfg, image, tree, work, [*candidate_files, feature_rel], work / f"select-{label}",
            extra_files={feature_rel: feature_host})

    base_tests = reports["baseline"]["tests"]
    ref_tests = reports["reference"]["tests"]
    if reports["baseline"]["collect_errors"] and any(
            not e["nodeid"].startswith(feature_rel) for e in reports["baseline"]["collect_errors"]):
        raise ValidationError(f"baseline collection errors: {reports['baseline']['collect_errors']}")

    pass_to_pass = sorted(n for n in base_tests
                          if not n.startswith(feature_rel)
                          and base_tests[n] == "passed" and ref_tests.get(n) == "passed")
    regressions = sorted(n for n in base_tests
                         if not n.startswith(feature_rel)
                         and base_tests[n] == "passed" and ref_tests.get(n) != "passed")
    feature_ids = sorted(n for n in ref_tests if n.startswith(feature_rel))
    passing_on_baseline = sorted(n for n in feature_ids if base_tests.get(n) == "passed")
    failing_with_reference = sorted(n for n in feature_ids if ref_tests.get(n) != "passed")
    fail_to_pass = sorted(n for n in feature_ids
                          if base_tests.get(n) != "passed" and ref_tests.get(n) == "passed")
    not_passing_on_baseline = {n: base_tests.get(n, "not-collected") for n in fail_to_pass}

    problems = []
    if regressions:
        problems.append(f"reference breaks {len(regressions)} upstream tests: {regressions[:5]}")
    if passing_on_baseline:
        problems.append(f"feature tests pass on the untouched baseline: {passing_on_baseline}")
    if failing_with_reference:
        problems.append(f"feature tests fail with the reference: {failing_with_reference}")
    if len(fail_to_pass) < 5:
        problems.append(f"only {len(fail_to_pass)} fail_to_pass tests (minimum 5)")

    per_file = {}
    for n in pass_to_pass:
        per_file[n.split("::")[0]] = per_file.get(n.split("::")[0], 0) + 1
    skipped_or_xfail = sorted(n for n in base_tests if not n.startswith(feature_rel)
                              and base_tests[n] in ("skipped", "xfailed", "xpassed"))
    return {
        "baseline_tree": baseline_tree,
        "reference_tree": patched_tree,
        "patch_text": patch_text,
        "feature_rel": feature_rel,
        "fail_to_pass": fail_to_pass,
        "pass_to_pass": pass_to_pass,
        "problems": problems,
        "selection": {
            "changed_symbols": changes,
            "candidate_files": candidate_files,
            "rationale": rationale,
            "pass_to_pass_per_file": per_file,
            "excluded_skipped_or_xfail": len(skipped_or_xfail),
            "regressions": regressions,
            "baseline_feature_outcomes": not_passing_on_baseline,
        },
    }


def mutants_for(recipe: FeatureRecipe) -> List[Tuple[str, str, str, List[PatchOp]]]:
    """(kind, id, description, ops-on-baseline) for semantic mutants and op ablations."""
    reference = recipe.patch()
    out = []
    for m in recipe.mutants():
        out.append(("semantic", m.mutant_id, m.description, m.ops))
    for index, op in enumerate(reference):
        first_line = (op.old.strip().splitlines() or [op.path])[0][:60]
        out.append(("ablation", f"drop-edit-{index + 1}",
                    f"reference without edit {index + 1} of {len(reference)} "
                    f"({op.path}: '{first_line}')", []))
    return out


def run_mutation_testing(cfg: TargetConfig, recipe: FeatureRecipe, image: str,
                         checkout: Path, task_tests_dir: Path, work: Path) -> Dict:
    reference = recipe.patch()
    records = []
    for kind, mutant_id, description, ops in mutants_for(recipe):
        tree = export_tree(checkout, cfg.base_commit, work / "mutants" / mutant_id / "tree")
        try:
            if kind == "semantic":
                apply_ops(tree, reference)
                apply_ops(tree, ops)
            else:
                index = int(mutant_id.rsplit("-", 1)[1]) - 1
                apply_ops(tree, [op for i, op in enumerate(reference) if i != index])
        except PatchError as exc:
            records.append({"kind": kind, "mutant_id": mutant_id, "description": description,
                            "status": "not-applicable", "detail": str(exc)[:300]})
            continue
        g = grade(cfg, image, tree, task_tests_dir, work / "mutants" / mutant_id, "grade")
        f2p = g.results.get("fail_to_pass", {})
        failing = sorted(n for n, o in f2p.get("outcomes", {}).items() if o != "passed")
        p2p = g.results.get("pass_to_pass", {})
        p2p_failing = sorted(n for n, o in p2p.get("outcomes", {}).items() if o != "passed")
        status = ("survived" if g.reward == 1.0 else
                  "killed" if g.reward is not None else "environment-error")
        records.append({
            "kind": kind, "mutant_id": mutant_id, "description": description,
            "status": status, "reward": g.reward,
            "package_importable": g.results.get("package_importable"),
            "fail_to_pass_failing": len(failing), "fail_to_pass_total": f2p.get("expected"),
            "detected_by": failing[:6], "pass_to_pass_failing": len(p2p_failing),
            "regression_detected_by": p2p_failing[:3], "duration_s": g.duration_s,
        })
        shutil.rmtree(work / "mutants" / mutant_id / "tree", ignore_errors=True)

    def score(kind):
        rows = [r for r in records if r["kind"] == kind and r["status"] in ("killed", "survived")]
        killed = sum(1 for r in rows if r["status"] == "killed")
        return {"total": len(rows), "killed": killed,
                "score": round(killed / len(rows), 4) if rows else None}

    return {"mutants": records, "semantic": score("semantic"), "ablation": score("ablation")}


def asdict_grade(g: GradeResult) -> Dict:
    d = asdict(g)
    for manifest in ("fail_to_pass", "pass_to_pass"):
        section = d["results"].get(manifest)
        if isinstance(section, dict) and "outcomes" in section:
            outcomes = section["outcomes"]
            section["outcome_counts"] = {}
            for o in outcomes.values():
                section["outcome_counts"][o] = section["outcome_counts"].get(o, 0) + 1
            if manifest == "pass_to_pass":
                section["outcomes"] = {k: v for k, v in outcomes.items() if v != "passed"}
                section["outcomes_note"] = "only non-passing outcomes listed"
    return d
