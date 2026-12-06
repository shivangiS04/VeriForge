"""AI Coding Evaluation Runner and deterministic replay of stored challenges.

`evaluate_candidate` takes a stored challenge plus a candidate solution - either a full
solution directory or a unified diff - and executes the challenge's hidden acceptance
suite and the repository's pre-existing suite against it. `replay_challenge` re-executes
a stored challenge's own reference artefacts to prove the archived evidence still holds.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .models import PatchOp
from .patching import PatchError, apply_patch
from .validate import make_snapshot, run_pytest


class EvaluationError(RuntimeError):
    pass


def load_challenge_dir(run_dir: str, task_id: str) -> Dict:
    cdir = Path(run_dir) / "challenges" / task_id
    if not cdir.exists():
        raise EvaluationError(f"no challenge {task_id!r} under {run_dir}")
    meta = json.loads((cdir / "reference" / "tests_meta.json").read_text())
    test_file = next((cdir / "reference" / "tests").glob("*.py"))
    return {
        "dir": cdir,
        "spec": json.loads((cdir / "candidate" / "task.json").read_text()),
        "provenance": json.loads((cdir / "provenance.json").read_text()),
        "patch_ops": [PatchOp(**op) for op in
                      json.loads((cdir / "reference" / "patch.json").read_text())],
        "tests_install_path": meta["install_path"],
        "tests_source": test_file.read_text(),
        "test_names": meta["test_names"],
    }


def _install_tests(snapshot: str, install_path: str, source: str) -> None:
    target = Path(snapshot) / install_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source)


def _apply_unified_diff(snapshot: str, diff_path: str) -> None:
    proc = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", str(Path(diff_path).resolve())],
        cwd=snapshot, capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        raise EvaluationError(f"git apply failed: {proc.stderr.strip()[:500]}")


def evaluate_candidate(
    repo_root: str,
    challenge: Dict,
    solution_dir: Optional[str] = None,
    diff_path: Optional[str] = None,
    timeout: int = 180,
    label: str = "candidate",
) -> Dict:
    """Run a challenge's hidden suite against a candidate solution.

    Exactly one of `solution_dir` (a complete modified copy of the repository) or
    `diff_path` (a unified diff against the pinned baseline) must be supplied.
    """
    if bool(solution_dir) == bool(diff_path):
        raise EvaluationError("supply exactly one of solution_dir or diff_path")

    started = time.time()
    workdir = tempfile.mkdtemp(prefix="vf-eval-")
    try:
        if solution_dir:
            snapshot = make_snapshot(solution_dir, workdir, f"{label}-solution")
            applied = "solution_dir"
        else:
            snapshot = make_snapshot(repo_root, workdir, f"{label}-solution")
            _apply_unified_diff(snapshot, diff_path)
            applied = "unified_diff"

        regression = run_pytest(snapshot, "candidate_existing_suite", timeout=timeout)
        _install_tests(snapshot, challenge["tests_install_path"], challenge["tests_source"])
        acceptance = run_pytest(
            snapshot, "candidate_acceptance_tests",
            [challenge["tests_install_path"]], timeout=timeout,
        )

        failures = [o for o in acceptance.outcomes if o.status in ("failed", "error")]
        env_problem = acceptance.environment_failure or regression.environment_failure
        passed = (
            not env_problem
            and acceptance.passed > 0
            and not failures
            and regression.failed == 0
            and regression.errors == 0
        )
        criteria = challenge["spec"].get("acceptance_criteria", [])
        return {
            "task_id": challenge["spec"]["task_id"],
            "title": challenge["spec"]["title"],
            "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "solution_applied_via": applied,
            "overall": "PASS" if passed else ("ENVIRONMENT_ERROR" if env_problem else "FAIL"),
            "acceptance": {
                "passed": acceptance.passed,
                "failed": acceptance.failed,
                "errors": acceptance.errors,
                "total": len(acceptance.outcomes),
                "exit_code": acceptance.exit_code,
                "duration_s": acceptance.duration_s,
                "results": [
                    {"name": o.name, "status": o.status,
                     "message": o.message[:400], "duration_s": o.duration_s}
                    for o in acceptance.outcomes
                ],
            },
            "regression": {
                "passed": regression.passed,
                "failed": regression.failed,
                "errors": regression.errors,
                "total": len(regression.outcomes),
                "status": "ok" if regression.failed == regression.errors == 0 else "regressed",
                "failing": [o.name for o in regression.outcomes
                            if o.status in ("failed", "error")],
            },
            "acceptance_criteria": {
                "declared": len(criteria),
                "verified_collectively_by": len(acceptance.outcomes),
                "note": "the hidden suite verifies the criteria as a set; it does not claim a "
                        "one-to-one mapping between criterion and test",
                "status": "all criteria exercised and satisfied" if passed
                          else "at least one criterion is not satisfied",
            },
            "diagnostics": {
                "failing_tests": [
                    {"name": o.name, "status": o.status, "message": o.message[:600]}
                    for o in failures
                ],
                "environment_note": acceptance.note or regression.note or None,
                "stdout_tail": acceptance.stdout_tail[-2500:],
            },
            "duration_s": round(time.time() - started, 3),
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def replay_challenge(
    repo_root: str, challenge: Dict, timeout: int = 180, verify_hash: bool = True
) -> Dict:
    """Re-execute a stored challenge's archived artefacts against the pinned repository."""
    from .ingest import ingest

    started = time.time()
    notes: List[str] = []
    recorded_hash = challenge["provenance"].get("repo_content_hash")
    current_hash = None
    if verify_hash:
        current_hash = ingest(repo_root).content_hash
        if recorded_hash and current_hash != recorded_hash:
            notes.append(
                "repository content hash differs from the recorded one - replaying against a "
                "changed repository"
            )

    workdir = tempfile.mkdtemp(prefix="vf-replay-")
    try:
        baseline = make_snapshot(repo_root, workdir, "replay-baseline")
        _install_tests(baseline, challenge["tests_install_path"], challenge["tests_source"])
        baseline_run = run_pytest(
            baseline, "replay_baseline_acceptance",
            [challenge["tests_install_path"]], timeout=timeout,
        )

        reference = make_snapshot(repo_root, workdir, "replay-reference")
        try:
            apply_patch(reference, challenge["patch_ops"])
            patch_ok = True
        except PatchError as exc:
            patch_ok = False
            notes.append(f"stored reference patch no longer applies: {exc}")
        reference_run = None
        regression_run = None
        if patch_ok:
            regression_run = run_pytest(reference, "replay_reference_existing", timeout=timeout)
            _install_tests(reference, challenge["tests_install_path"], challenge["tests_source"])
            reference_run = run_pytest(
                reference, "replay_reference_acceptance",
                [challenge["tests_install_path"]], timeout=timeout,
            )

        baseline_failures = [o.name for o in baseline_run.outcomes
                             if o.status in ("failed", "error")]
        reproduced = bool(
            patch_ok and baseline_failures and reference_run
            and reference_run.failed == 0 and reference_run.errors == 0
            and reference_run.passed > 0
        )
        return {
            "task_id": challenge["spec"]["task_id"],
            "replayed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "recorded_content_hash": recorded_hash,
            "current_content_hash": current_hash,
            "content_hash_matches": (current_hash == recorded_hash) if current_hash else None,
            "patch_applies": patch_ok,
            "baseline_failures": len(baseline_failures),
            "baseline_failing_tests": baseline_failures,
            "reference_passed": reference_run.passed if reference_run else 0,
            "reference_failed": (reference_run.failed + reference_run.errors) if reference_run else None,
            "regression_passed": regression_run.passed if regression_run else 0,
            "regression_failed": (regression_run.failed + regression_run.errors) if regression_run else None,
            "evidence_reproduced": reproduced,
            "notes": notes,
            "duration_s": round(time.time() - started, 3),
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
