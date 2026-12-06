#!/usr/bin/env python3
"""One-command demonstration of the whole VeriForge pipeline.

Runs the factory end to end, replays the stored evidence, then shows the evaluation
runner passing the reference solution and failing two deliberately partial candidates.
Every number it prints is measured during the run.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from veriforge.evaluate import evaluate_candidate, load_challenge_dir, replay_challenge  # noqa: E402
from veriforge.generate import run_pipeline                                              # noqa: E402

SOURCE = str(ROOT / "fixtures" / "shopcart")
CANDIDATES = {
    "VF-DIGITAL-SHIPPING": "digital_shipping_naive.diff",
    "VF-QUANTITY-VALIDATION": "quantity_validation_naive.diff",
}


def rule(title: str) -> None:
    print(f"\n\033[1m{title}\033[0m\n" + "-" * len(title))


def main() -> int:
    rule("0. The target repository's own test suite, before VeriForge touches anything")
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=SOURCE,
                          capture_output=True, text=True)
    print(proc.stdout.strip().splitlines()[-1])

    rule("1. Generate, validate, score and package challenges")
    manifest = run_pipeline(source=SOURCE, repeats=2)
    run_dir = manifest["run_dir"]
    t = manifest["totals"]
    print(f"\nrun {manifest['run_id']}")
    print(f"  tasks generated / validated / rejected : {t['tasks_generated']} / "
          f"{t['tasks_validated']} / {t['tasks_rejected']}")
    print(f"  acceptance test functions (cases)      : {t['acceptance_test_functions']} "
          f"({t['acceptance_test_cases']})")
    print(f"  cases failing on the untouched baseline: {t['baseline_failures_confirmed']}")
    print(f"  pre-existing tests re-run              : {t['regression_tests_rerun']}")
    print(f"  repeat runs that matched               : {t['deterministic_repeats_matching']}"
          f"/{t['tasks_generated']}")
    v = manifest["variation"]
    print(f"  mean pairwise similarity               : {v['mean_similarity']} "
          f"(max {v['max_similarity']}), {v['distinct_categories']} categories, "
          f"{len(v['near_duplicate_pairs'])} near-duplicates")

    rule("2. Replay the stored artefacts (deterministic evidence)")
    for c in manifest["challenges"]:
        r = replay_challenge(SOURCE, load_challenge_dir(run_dir, c["task_id"]))
        print(f"  {'REPRODUCED' if r['evidence_reproduced'] else 'NOT REPRODUCED':<14} "
              f"{c['task_id']:<34} hash_match={r['content_hash_matches']} "
              f"baseline_fail={r['baseline_failures']:<3} ref_pass={r['reference_passed']:<3} "
              f"regression={r['regression_passed']}")

    rule("3. Evaluation runner: the reference solution must PASS")
    for c in manifest["challenges"]:
        diff = Path(run_dir) / "challenges" / c["task_id"] / "reference" / "patch.diff"
        res = evaluate_candidate(SOURCE, load_challenge_dir(run_dir, c["task_id"]),
                                 diff_path=str(diff))
        print(f"  {res['overall']:<6} {c['task_id']:<34} "
              f"acceptance {res['acceptance']['passed']}/{res['acceptance']['total']}  "
              f"regression {res['regression']['status']}")

    rule("4. Evaluation runner: deliberately partial candidates must FAIL")
    for prefix, name in CANDIDATES.items():
        task = next((c["task_id"] for c in manifest["challenges"]
                     if c["task_id"].startswith(prefix)), None)
        if not task:
            continue
        res = evaluate_candidate(SOURCE, load_challenge_dir(run_dir, task),
                                 diff_path=str(ROOT / "demo" / "candidates" / name))
        print(f"  {res['overall']:<6} {name:<34} "
              f"acceptance {res['acceptance']['passed']}/{res['acceptance']['total']}")
        for f in res["diagnostics"]["failing_tests"][:4]:
            first = (f["message"] or "").splitlines()
            print(f"         caught: {f['name'].split('::')[-1]} - "
                  f"{(first[0] if first else '')[:70]}")

    rule("Artefacts")
    print(f"  {run_dir}/REPORT.md")
    print(f"  {run_dir}/manifest.json, validation_report.json, variation_report.json")
    print(f"  {run_dir}/challenges/<TASK-ID>/candidate/   (what a candidate sees)")
    print(f"  {run_dir}/challenges/<TASK-ID>/reference/   (patch + hidden tests)")
    print("\n  dashboard: python3 -m uvicorn web.server:app --port 8000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
