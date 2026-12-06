"""Replay: prove that committed task packages are reproducible.

For every task recorded in a factory run this

1. re-verifies the baseline checkout (exact SHA, clean tree);
2. regenerates the package into a scratch directory with the same recipe, manifests and
   metadata inputs, and compares its digest with the committed package (byte-identical
   regeneration);
3. re-grades the committed package in its container: untouched baseline (expect 0.0)
   and the committed ``solution/reference.patch`` applied with ``git apply`` (expect 1.0);
4. optionally repeats ``harbor run`` with the nop and oracle agents.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from . import container, harbor_cli, localval, package, templates
from .baseline import TargetConfig, prepare_checkout, verify_baseline
from .factory import package_digest
from .features import get_recipe


def _metadata_from(task_toml: Path) -> Dict:
    import tomllib
    return tomllib.loads(task_toml.read_text()).get("metadata", {})


def replay(run_dir: Path, dataset: str, harbor_runs: bool = False,
           workspace: str = ".work") -> Dict:
    summary = json.loads((run_dir / "summary.json").read_text())
    cfg = TargetConfig.load("click")
    checkout = prepare_checkout(cfg, Path(workspace).resolve() / "checkouts", fetch_upstream=False)
    baseline = verify_baseline(cfg, checkout)
    if not baseline.ok:
        raise RuntimeError(f"baseline verification failed: {baseline.checks}")
    dockerfile = templates.dockerfile(cfg)
    scratch = Path(workspace).resolve() / "replay" / summary["run_id"]
    if scratch.exists():
        shutil.rmtree(scratch)
    (scratch / "image").mkdir(parents=True)
    (scratch / "image" / "Dockerfile").write_text(dockerfile)
    image = container.build_image(scratch / "image", container.image_tag_for(dockerfile))

    rows = []
    for task in summary["tasks"]:
        if task["status"] != "BUILT":
            continue
        tdir = Path(dataset) / task["task_id"]
        recipe = get_recipe(task["recipe_id"])
        committed = package_digest(tdir)
        f2p = json.loads((tdir / "tests" / "fail_to_pass.json").read_text())
        p2p = json.loads((tdir / "tests" / "pass_to_pass.json").read_text())
        regen = scratch / "regenerated" / task["task_id"]
        package.write_package(
            task_dir=regen, task_name=task["task_name"], recipe=recipe, cfg=cfg,
            patch_text=(tdir / "solution" / "reference.patch").read_text(),
            fail_to_pass=f2p, pass_to_pass=p2p, metadata=_metadata_from(tdir / "task.toml"))
        regenerated = package_digest(regen)

        base_tree = localval.export_tree(checkout, cfg.base_commit, scratch / task["task_id"] / "baseline")
        ref_tree = localval.export_tree(checkout, cfg.base_commit, scratch / task["task_id"] / "reference")
        subprocess.run(["git", "init", "--quiet"], cwd=ref_tree, check=True)
        subprocess.run(["git", "apply", str((tdir / "solution" / "reference.patch").resolve())],
                       cwd=ref_tree, check=True, capture_output=True)
        # Grade logs go to their own directory: grade() empties scratch/<label>, which
        # must never be the source tree being graded.
        grades_dir = scratch / task["task_id"] / "grades"
        g_base = localval.grade(cfg, image["tag"], base_tree, (tdir / "tests").resolve(),
                                grades_dir, "baseline")
        g_ref = localval.grade(cfg, image["tag"], ref_tree, (tdir / "tests").resolve(),
                               grades_dir, "reference")
        row = {
            "task_id": task["task_id"],
            "package_sha256_recorded": task["package_sha256"],
            "package_sha256_committed": committed,
            "package_sha256_regenerated": regenerated,
            "package_sha256_match": committed == regenerated == task["package_sha256"],
            "baseline_reward": g_base.reward, "reference_reward": g_ref.reward,
            "recorded": task["local"],
        }
        if harbor_runs:
            jobs = scratch / "harbor-jobs"
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            row["harbor"] = {}
            for agent in ("nop", "oracle"):
                res = harbor_cli.run_agent(tdir.resolve(), agent, jobs, f"{task['task_id']}-{agent}-{stamp}")
                trial = res["trials"][0] if res["trials"] else {}
                row["harbor"][agent] = {"reward": trial.get("reward"),
                                        "exception": trial.get("exception"),
                                        "verifier": trial.get("verifier")}
        row["reproduced"] = (row["package_sha256_match"] and g_base.reward == 0.0
                             and g_ref.reward == 1.0 and (
                                 not harbor_runs or (row["harbor"]["nop"]["reward"] == 0.0
                                                     and row["harbor"]["oracle"]["reward"] == 1.0)))
        rows.append(row)
    result = {"run_id": summary["run_id"],
              "replayed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "baseline": {"commit": baseline.commit, "tree": baseline.tree, "ok": baseline.ok},
              "image": image, "harbor_runs": harbor_runs, "tasks": rows}
    path = run_dir / ("replay_harbor.json" if harbor_runs else "replay.json")
    path.write_text(json.dumps(result, indent=2) + "\n")
    result["path"] = str(path)
    return result
