"""End-to-end Harbor task factory run.

    target config -> Harbor version gate -> Docker check -> exact baseline checkout +
    verification -> environment image -> upstream suite in the image -> repository map ->
    proposals -> screening/selection -> per task: reference patch, manifests, package
    (harbor task init), local container proof, mutation testing -> harbor lint + Harbor
    TaskConfig loader -> harbor run nop/oracle per task -> isolation probe -> variation
    report -> run report

Every stage writes its evidence under ``runs/harbor/<run_id>/``. Task packages are written
to the dataset directory and contain no timestamps or run ids, so regenerating them from
the same baseline is byte-for-byte reproducible (checked with ``package_digest``).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .. import PROMPT_TEMPLATE_VERSION, __version__
from ..patching import patch_stats
from . import FACTORY_VERSION, container, harbor_cli, localval, package, templates
from .baseline import BaselineError, TargetConfig, prepare_checkout, upstream_commit, verify_baseline
from .catalog import Proposal, generate_proposals
from .features import get_recipe
from .features.base import FeatureRecipe
from .repo_map import build_repo_map, upstream_api_identifiers
from .screening import screen
from .variation_report import task_variation

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNS_ROOT = REPO_ROOT / "runs" / "harbor"
PROBE_AGENT = "veriforge_probe:IsolationProbeAgent"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")


def package_digest(task_dir: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(task_dir.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(str(p.relative_to(task_dir)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def count_tests(source: str) -> int:
    return sum(1 for n in ast.walk(ast.parse(source))
               if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"))


def _synthesize(provider, p: Proposal, checkout: str, package_dir: str) -> Optional[FeatureRecipe]:
    """Ask a live provider for an implementation; register it as a DynamicRecipe."""
    from .features.base import _REGISTRY
    from .features.dynamic import DynamicRecipe
    modules = sorted({pt.split(".")[1] for pt in p.entry.integration_points
                      if pt.count(".") >= 1 and pt.split(".")[1] != "__init__"})
    files = {f"{package_dir}/{m}.py": (Path(checkout) / package_dir / f"{m}.py").read_text()
             for m in modules if (Path(checkout) / package_dir / f"{m}.py").exists()}
    data = provider.synthesize_feature(p.to_dict()["entry"], files)
    recipe = DynamicRecipe(data, recipe_id=f"llm_{p.entry.capability_id}",
                           package_dir=package_dir, source=f"llm:{provider.model}")
    _REGISTRY[recipe.recipe_id] = recipe
    p.entry.recipe_id = recipe.recipe_id
    return recipe


def implementation_check(checkout: str, provider=None,
                         package_dir: str = "src/click") -> Callable[[Proposal], Dict]:
    def check(p: Proposal) -> Dict:
        recipe = get_recipe(p.entry.recipe_id) if p.entry.recipe_id else None
        synthesized = False
        if recipe is None and provider is not None:
            try:
                recipe = _synthesize(provider, p, checkout, package_dir)
                synthesized = True
            except Exception as exc:  # any provider/synthesis failure is a rejection
                return {"binds": False, "reason": f"LLM synthesis failed: "
                        f"{type(exc).__name__}: {str(exc)[:200]}"}
        if recipe is None:
            return {"binds": False, "reason": "no verified implementation strategy available "
                    "(no feature recipe; LLM synthesis not enabled for this run)"}
        problems = recipe.bind(checkout)
        files, added, removed = patch_stats(checkout, recipe.patch())
        return {"binds": not problems, "recipe_id": recipe.recipe_id, "problems": problems,
                "synthesized_by_llm": synthesized,
                "reason": "; ".join(problems) if problems else "binds to the baseline source",
                "files": files, "lines_added": added, "lines_removed": removed,
                "tests": count_tests(recipe.test_source()), "mutants": len(recipe.mutants())}
    return check


def _copy_trial_evidence(job_dir: Path, dest: Path) -> None:
    """Keep Harbor's own records; drop the bulky copied source tree (hashed instead)."""
    if dest.exists():
        shutil.rmtree(dest)
    for path in job_dir.rglob("*"):
        rel = path.relative_to(job_dir)
        if path.is_dir() or "artifacts" in rel.parts and "app" in rel.parts:
            continue
        if path.name.endswith("_report.json"):   # per-test outcome dumps; results.json has them
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        try:
            text = target.read_text()
        except UnicodeDecodeError:
            continue
        home = str(Path.home())
        if home in text:   # Harbor's records embed absolute paths; keep evidence portable
            target.write_text(text.replace(str(REPO_ROOT), "<repo>").replace(home, "<home>"))


def _metadata(cfg: TargetConfig, baseline: Dict, recipe: FeatureRecipe, proposal: Proposal,
              decision, f2p: List[str], p2p: List[str], provider: Dict) -> Dict:
    return {
        "repository": cfg.repository,
        "repository_url": cfg.repository_url,
        "repository_version": cfg.repository_version,
        "base_commit": cfg.base_commit,
        "base_tree": baseline["tree"],
        "license": cfg.license,
        "task_type": "feature",
        "category": recipe.category,
        "difficulty": recipe.difficulty,
        "title": recipe.title,
        "feature_id": recipe.recipe_id,
        "new_api": list(recipe.new_api),
        "integration_points": list(recipe.integration_points),
        "estimated_minutes": recipe.estimated_minutes,
        "fail_to_pass_count": len(f2p),
        "pass_to_pass_count": len(p2p),
        "proposal_id": proposal.proposal_id,
        "selection_score": decision.score,
        "generator": f"veriforge-harbor-factory {FACTORY_VERSION}",
        "generation_mode": provider.get("mode", "offline-deterministic"),
        "prompt_template_version": PROMPT_TEMPLATE_VERSION,
        "harbor_version_required": "0.25.x",
    }


def run_factory(
    *,
    target: str = "click",
    repository: Optional[str] = None,
    base_commit: Optional[str] = None,
    count: int = 5,
    output: str = "datasets/veriforge",
    workspace: str = ".work",
    run_dir: Optional[str] = None,
    harbor_runs: bool = True,
    mutation: bool = True,
    probe: bool = True,
    provider_name: str = "deterministic",
    model: Optional[str] = None,
    on_event: Optional[Callable[[Dict], None]] = None,
) -> Dict:
    emit = on_event or (lambda e: None)
    started = time.time()

    def stage(name: str, status: str, **extra) -> None:
        emit({"stage": name, "status": status, "at": _now(), **extra})

    cfg = TargetConfig.load(target)
    if repository and repository.rstrip("/").removesuffix(".git") not in (
            cfg.repository, cfg.repository_url):
        raise BaselineError(f"repository {repository!r} does not match the target "
                            f"configuration ({cfg.repository})")
    if base_commit and base_commit != cfg.base_commit:
        raise BaselineError(f"--base-commit {base_commit} is not the approved baseline "
                            f"{cfg.base_commit} recorded in configs/targets/{cfg.target_id}.json")

    run_id = f"harbor_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{cfg.base_commit[:8]}"
    rdir = Path(run_dir) if run_dir else RUNS_ROOT / run_id
    rdir.mkdir(parents=True, exist_ok=True)
    work = Path(workspace).resolve() / "runs" / run_id
    work.mkdir(parents=True, exist_ok=True)
    out = Path(output).resolve()
    out.mkdir(parents=True, exist_ok=True)

    # ---- 1. toolchain ---------------------------------------------------------
    stage("toolchain", "running")
    harbor_info = harbor_cli.require_version()
    docker_ok, docker_detail = container.docker_available()
    if not docker_ok:
        raise container.ContainerError(f"Docker is not available: {docker_detail}")
    _write(rdir / "toolchain.json", {"harbor": harbor_info, "docker_server": docker_detail,
                                     "docker_client": container.docker_bin(),
                                     "veriforge": __version__, "factory": FACTORY_VERSION})
    stage("toolchain", "done", harbor=harbor_info["harbor_version"], docker=docker_detail)

    # ---- 2. baseline ----------------------------------------------------------
    stage("baseline", "running", commit=cfg.base_commit)
    checkout = prepare_checkout(cfg, Path(workspace).resolve() / "checkouts")
    record = verify_baseline(cfg, checkout)
    baseline = record.to_dict()
    baseline["checkout_dir"] = os.path.relpath(record.checkout_dir, REPO_ROOT)
    baseline["upstream_ref_commit"] = upstream_commit(checkout)
    _write(rdir / "baseline.json", baseline)
    if not record.ok:
        raise BaselineError(f"baseline verification failed: {record.checks}")
    stage("baseline", "done", commit=record.commit, tree=record.tree, version=record.version)

    # ---- 3. environment image + upstream suite --------------------------------
    stage("environment", "running")
    dockerfile = templates.dockerfile(cfg)
    ctx_dir = work / "image-context"
    ctx_dir.mkdir(parents=True, exist_ok=True)
    (ctx_dir / "Dockerfile").write_text(dockerfile)
    image = container.build_image(ctx_dir, container.image_tag_for(dockerfile),
                                  rdir / "logs" / "environment_build.log")
    stage("environment", "done", image=image["tag"])

    stage("baseline_suite", "running")
    suite_report = localval.run_pytest_report(
        cfg, image["tag"], checkout, work, [cfg.tests_dir], work / "baseline-suite")
    outcomes: Dict[str, int] = {}
    for o in suite_report["tests"].values():
        outcomes[o] = outcomes.get(o, 0) + 1
    suite_ok = suite_report["exitstatus"] == 0 and not outcomes.get("failed") and \
        not outcomes.get("error") and not suite_report["collect_errors"]
    shutil.copy(work / "baseline-suite" / "out" / "pytest.log",
                rdir / "logs" / "baseline_upstream_suite.log")
    _write(rdir / "baseline_suite.json", {
        "command": f"python -m pytest {cfg.tests_dir}  (inside {image['tag']}, network disabled)",
        "image": image, "exitstatus": suite_report["exitstatus"], "outcomes": outcomes,
        "collect_errors": suite_report["collect_errors"], "ok": suite_ok})
    if not suite_ok:
        raise BaselineError(f"upstream test suite does not pass at the baseline: {outcomes}")
    stage("baseline_suite", "done", outcomes=outcomes)

    # ---- 4. repository intelligence + proposals + screening -----------------
    stage("analyze", "running")
    repo = build_repo_map(str(checkout), cfg.package_dir, cfg.tests_dir)
    _write(rdir / "repo_map.json", {"summary": repo.summary(), "public_api": repo.public_api,
                                    "classes": {k: v.__dict__ for k, v in repo.classes.items()},
                                    "maintenance_notes": repo.maintenance_notes,
                                    "tests": repo.tests})
    upstream_ids = upstream_api_identifiers(str(checkout), "refs/veriforge/upstream",
                                            cfg.package_dir)
    stage("analyze", "done", classes=len(repo.classes), public_api=len(repo.public_api))

    provider_info = {"provider": "deterministic-catalog", "mode": "offline-deterministic",
                     "live_model_calls": False}
    extra: List[Proposal] = []
    prov = None
    if provider_name == "anthropic":
        from ..providers.base import get_provider
        prov = get_provider("anthropic", model)
        extra, provider_info = prov.propose_features(repo.summary(), cfg.repository)
    stage("propose", "running")
    proposals = generate_proposals(repo, extra)
    _write(rdir / "proposals.json", {"provider": provider_info,
                                     "proposals": [p.to_dict() for p in proposals]})
    screening = screen(proposals, repo, count=count, upstream_identifiers=upstream_ids,
                       upstream_ref=f"{cfg.upstream_ref}@{baseline['upstream_ref_commit']}",
                       implementation_check=implementation_check(str(checkout), prov,
                                                                 cfg.package_dir))
    _write(rdir / "screening.json", {
        **{k: v for k, v in screening.items() if k not in ("selected_proposals", "decisions")},
        "decisions": [asdict(d) for d in screening["decisions"]]})
    stage("propose", "done", proposals=len(proposals), selected=len(screening["selected"]),
          funnel=screening["funnel"])
    if not screening["complete"]:
        raise RuntimeError(f"only {len(screening['selected'])} of {count} proposals survived "
                           "screening; refusing to pad the dataset")

    # ---- 5. per-task build + local proof --------------------------------------
    decisions = {d.proposal_id: d for d in screening["decisions"]}
    tasks: List[Dict] = []
    for index, proposal in enumerate(screening["selected_proposals"], 1):
        recipe = get_recipe(proposal.entry.recipe_id)
        task_id = f"{cfg.harbor['task_prefix']}-{index:03d}-{recipe.slug}"
        task_name = f"{cfg.harbor['dataset_org']}/{task_id}"
        task_dir = out / task_id
        twork = work / task_id
        tevid = rdir / "tasks" / task_id
        stage("task", "running", task_id=task_id)
        m = localval.prepare_manifests(cfg, recipe, image["tag"], checkout, twork)
        _write(tevid / "manifest_selection.json", m["selection"])
        if m["problems"]:
            tasks.append({"task_id": task_id, "status": "REJECTED", "problems": m["problems"]})
            _write(tevid / "rejection.json", m["problems"])
            stage("task", "rejected", task_id=task_id, problems=m["problems"])
            continue
        pkg = package.write_package(
            task_dir=task_dir, task_name=task_name, recipe=recipe, cfg=cfg,
            patch_text=m["patch_text"], fail_to_pass=m["fail_to_pass"],
            pass_to_pass=m["pass_to_pass"],
            metadata=_metadata(cfg, baseline, recipe, proposal, decisions[proposal.proposal_id],
                               m["fail_to_pass"], m["pass_to_pass"], provider_info))
        grades = [localval.grade(cfg, image["tag"], m["baseline_tree"], task_dir / "tests",
                                 twork / "grades", "baseline"),
                  localval.grade(cfg, image["tag"], m["reference_tree"], task_dir / "tests",
                                 twork / "grades", "reference"),
                  localval.grade(cfg, image["tag"], m["reference_tree"], task_dir / "tests",
                                 twork / "grades", "reference-repeat")]
        deterministic = (grades[1].outcome_map("fail_to_pass") == grades[2].outcome_map("fail_to_pass")
                         and grades[1].outcome_map("pass_to_pass") == grades[2].outcome_map("pass_to_pass")
                         and grades[1].reward == grades[2].reward)
        local = {
            "baseline_reward": grades[0].reward, "reference_reward": grades[1].reward,
            "reference_repeat_reward": grades[2].reward, "deterministic": deterministic,
            "grades": [localval.asdict_grade(g) for g in grades],
        }
        local["ok"] = (grades[0].reward == 0.0 and grades[1].reward == 1.0
                       and grades[2].reward == 1.0 and deterministic)
        _write(tevid / "local_validation.json", local)
        mut = None
        if mutation:
            stage("mutation", "running", task_id=task_id)
            mut = localval.run_mutation_testing(cfg, recipe, image["tag"], checkout,
                                                task_dir / "tests", twork)
            _write(tevid / "mutation.json", mut)
        files, added, removed = patch_stats(str(checkout), recipe.patch())
        tasks.append({
            "task_id": task_id, "task_name": task_name, "task_dir": os.path.relpath(task_dir, REPO_ROOT),
            "status": "BUILT" if local["ok"] else "REJECTED",
            "proposal_id": proposal.proposal_id, "recipe_id": recipe.recipe_id,
            "title": recipe.title, "category": recipe.category, "difficulty": recipe.difficulty,
            "fail_to_pass": len(m["fail_to_pass"]), "pass_to_pass": len(m["pass_to_pass"]),
            "pass_to_pass_files": len(m["selection"]["pass_to_pass_per_file"]),
            "patch": {"files": files, "lines_added": added, "lines_removed": removed},
            "local": {k: local[k] for k in ("baseline_reward", "reference_reward",
                                            "reference_repeat_reward", "deterministic", "ok")},
            "mutation": {"semantic": mut["semantic"], "ablation": mut["ablation"]} if mut else None,
            "scaffold": {k: pkg[k] for k in ("command", "schema_version", "scaffold_files",
                                             "removed_template_files")},
            "package_files": pkg["files"],
            "package_sha256": package_digest(task_dir),
        })
        stage("task", "done", task_id=task_id, f2p=len(m["fail_to_pass"]),
              p2p=len(m["pass_to_pass"]), local_ok=local["ok"])

    built = [t for t in tasks if t["status"] == "BUILT"]
    built_dirs = [REPO_ROOT / t["task_dir"] for t in built]

    # ---- 6. Harbor static validation ------------------------------------------
    stage("harbor_static", "running")
    lint_default = harbor_cli.lint(built_dirs)
    lint_all = harbor_cli.lint(built_dirs, select_all=True)
    loaded = harbor_cli.load_tasks(built_dirs)
    for entry in loaded:
        entry["path"] = os.path.relpath(entry["path"], REPO_ROOT)
    for lint in (lint_default, lint_all):
        lint["command"] = lint["command"].replace(str(REPO_ROOT) + "/", "")
        lint["raw"] = lint["raw"].replace(str(REPO_ROOT) + "/", "")
    static = {"lint_default": lint_default, "lint_select_all": lint_all, "task_loader": loaded,
              "ok": lint_default["exit_code"] == 0 and not lint_default["findings"]
              and all(e["ok"] for e in loaded)}
    _write(rdir / "harbor_static.json", static)
    stage("harbor_static", "done", ok=static["ok"],
          lint_findings=len(lint_default["findings"] or []),
          lint_all_findings=len(lint_all["findings"] or []))

    # ---- 7. Harbor execution: nop + oracle (+ isolation probe) ---------------
    harbor_results: Dict[str, Dict] = {}
    if harbor_runs:
        jobs = work / "harbor-jobs"
        for t in built:
            tdir = REPO_ROOT / t["task_dir"]
            runs = {}
            agents = [("nop", "nop"), ("oracle", "oracle")]
            if probe:
                agents.append(("isolation-probe", PROBE_AGENT))
            for label, agent in agents:
                stage("harbor_run", "running", task_id=t["task_id"], agent=label)
                env_backup = os.environ.get("PYTHONPATH")
                if agent == PROBE_AGENT:
                    os.environ["PYTHONPATH"] = str(REPO_ROOT / "harbor_agents")
                try:
                    res = harbor_cli.run_agent(tdir, agent, jobs, f"{t['task_id']}-{label}")
                finally:
                    if agent == PROBE_AGENT:
                        if env_backup is None:
                            os.environ.pop("PYTHONPATH", None)
                        else:
                            os.environ["PYTHONPATH"] = env_backup
                evidence_dir = rdir / "harbor-jobs" / f"{t['task_id']}-{label}"
                _copy_trial_evidence(Path(res["job_dir"]), evidence_dir)
                trial = res["trials"][0] if res["trials"] else {}
                probe_report = None
                if label == "isolation-probe" and trial.get("trial_dir"):
                    pr = Path(trial["trial_dir"]) / "agent" / "isolation_probe.json"
                    probe_report = json.loads(pr.read_text()) if pr.exists() else None
                runs[label] = {
                    "agent": agent, "command": res["command"].replace(str(REPO_ROOT) + "/", ""),
                    "exit_code": res["exit_code"], "duration_s": res["duration_s"],
                    "reward": trial.get("reward"), "reward_txt": trial.get("reward_txt"),
                    "exception": trial.get("exception"),
                    "exception_message": trial.get("exception_message"),
                    "verifier": trial.get("verifier"), "trial_name": trial.get("trial_name"),
                    "evidence_dir": os.path.relpath(evidence_dir, REPO_ROOT),
                    "isolation_probe": probe_report,
                }
                stage("harbor_run", "done", task_id=t["task_id"], agent=label,
                      reward=trial.get("reward"), exception=trial.get("exception"))
            harbor_results[t["task_id"]] = runs
            t["harbor"] = {k: v.get("reward") for k, v in runs.items()}
        _write(rdir / "harbor_runs.json", harbor_results)

    # ---- 8. the baseline checkout must be exactly as it was --------------------
    after = verify_baseline(cfg, checkout)
    baseline_untouched = {"commit": after.commit, "tree": after.tree, "clean": after.clean,
                          "content_hash_unchanged": after.content_hash == record.content_hash,
                          "ok": after.ok and after.content_hash == record.content_hash}
    _write(rdir / "baseline_after_run.json", baseline_untouched)

    # ---- 9. variation + summary ------------------------------------------------
    variation = task_variation([(t, get_recipe(t["recipe_id"]),
                                 json.loads((rdir / "tasks" / t["task_id"] / "manifest_selection.json").read_text()))
                                for t in built])
    _write(rdir / "variation.json", variation)

    def harbor_ok(t):
        h = harbor_results.get(t["task_id"], {})
        return (h.get("nop", {}).get("reward") == 0.0 and h.get("oracle", {}).get("reward") == 1.0
                and not h.get("nop", {}).get("exception") and not h.get("oracle", {}).get("exception"))

    summary = {
        "run_id": run_id,
        "created_at": _now(),
        "duration_s": round(time.time() - started, 1),
        "target": {"repository": cfg.repository, "repository_url": cfg.repository_url,
                   "version": cfg.repository_version, "base_commit": cfg.base_commit,
                   "base_tree": baseline["tree"], "license": cfg.license},
        "generation": provider_info,
        "dataset_dir": os.path.relpath(out, REPO_ROOT),
        "totals": {
            "proposals": screening["proposals"],
            "selected": len(screening["selected"]),
            "rejected_in_screening": screening["proposals"] - len(screening["selected"]),
            "screening_funnel": screening["funnel"],
            "tasks_built": len(built),
            "tasks_rejected_in_validation": len(tasks) - len(built),
            "fail_to_pass_tests": sum(t["fail_to_pass"] for t in built),
            "pass_to_pass_tests": sum(t["pass_to_pass"] for t in built),
            "local_proof_ok": sum(1 for t in built if t["local"]["ok"]),
            "harbor_static_ok": static["ok"],
            "baseline_untouched_after_run": baseline_untouched["ok"],
            "harbor_nop_reward_0": sum(1 for t in built
                                       if harbor_results.get(t["task_id"], {}).get("nop", {}).get("reward") == 0.0),
            "harbor_oracle_reward_1": sum(1 for t in built
                                          if harbor_results.get(t["task_id"], {}).get("oracle", {}).get("reward") == 1.0),
            "harbor_runs_executed": sum(len(v) for v in harbor_results.values()),
            "tasks_fully_validated": sum(1 for t in built if t["local"]["ok"] and harbor_ok(t)),
        },
        "tasks": tasks,
        "variation": {k: v for k, v in variation.items() if k != "pairs"},
    }
    _write(rdir / "summary.json", summary)
    _write(out / "dataset_manifest.json", {
        "dataset": f"{cfg.harbor['dataset_org']}/click-features",
        "generator": f"veriforge-harbor-factory {FACTORY_VERSION}",
        "repository": cfg.repository, "repository_version": cfg.repository_version,
        "base_commit": cfg.base_commit, "base_tree": baseline["tree"], "license": cfg.license,
        "harbor_version_required": "0.25.x",
        "tasks": [{"task_id": t["task_id"], "task_name": t["task_name"], "title": t["title"],
                   "category": t["category"], "difficulty": t["difficulty"],
                   "fail_to_pass": t["fail_to_pass"], "pass_to_pass": t["pass_to_pass"],
                   "package_sha256": t["package_sha256"]} for t in built],
    })
    from .report import write_run_report
    write_run_report(rdir, summary, baseline, screening, harbor_results, variation)
    stage("report", "done", run_dir=str(rdir))
    summary["run_dir"] = str(rdir)
    return summary
