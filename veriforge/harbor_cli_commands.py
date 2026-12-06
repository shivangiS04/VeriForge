"""`veriforge harbor ...` commands: the Harbor v0.25.x task factory workflow.

    veriforge harbor doctor                      toolchain: Harbor 0.25.x, Docker
    veriforge harbor verify-baseline             clone + verify the approved commit
    veriforge harbor inspect                     static repository map of the target
    veriforge harbor propose --count 5           proposals + screening (no build)
    veriforge harbor generate --count 5 ...      full factory run (build, prove, package,
                                                 lint, harbor run nop/oracle, report)
    veriforge harbor lint                        harbor lint + Harbor TaskConfig loader
    veriforge harbor run --agent nop|oracle      harbor run on dataset tasks
    veriforge harbor replay                      re-prove packaged tasks, compare with record
    veriforge harbor report                      print a run's REPORT.md
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATASET = "datasets/veriforge"
HARBOR_RUNS = REPO_ROOT / "runs" / "harbor"


def _print_event(event):
    stage = event.get("stage", "?")
    status = event.get("status", "")
    extra = {k: v for k, v in event.items() if k not in ("stage", "status", "at")}
    detail = " ".join(f"{k}={v}" for k, v in extra.items())
    print(f"  [{stage:<15}] {status:<8} {detail}"[:240], flush=True)


def _dataset_tasks(dataset: str, task: str = None):
    root = Path(dataset)
    dirs = sorted(p for p in root.iterdir() if (p / "task.toml").exists())
    if task:
        dirs = [d for d in dirs if d.name == task or task in d.name]
    if not dirs:
        raise SystemExit(f"no task packages under {dataset}")
    return dirs


def _latest_run() -> Path:
    runs = sorted(p for p in HARBOR_RUNS.glob("harbor_*") if (p / "summary.json").exists())
    if not runs:
        raise SystemExit("no harbor factory runs found - run `veriforge harbor generate` first")
    return runs[-1]


def cmd_doctor(args) -> int:
    from .harbor_factory import container, harbor_cli
    ok = True
    try:
        info = harbor_cli.version()
        print(json.dumps(info, indent=2))
        ok = ok and info["ok"]
    except harbor_cli.HarborError as exc:
        print(f"harbor: {exc}")
        ok = False
    try:
        print(f"docker client: {container.docker_bin()}")
    except container.ContainerError as exc:
        print(f"docker client: {exc}")
        ok = False
    up, detail = container.docker_available()
    print(f"docker server: {'available ' + detail if up else 'UNAVAILABLE: ' + detail}")
    if not up:
        print("hint: start the engine (e.g. `colima start`) and `. scripts/harbor_env.sh`")
    print(f"ANTHROPIC_API_KEY configured: {bool(os.environ.get('ANTHROPIC_API_KEY'))}")
    return 0 if ok and up else 1


def cmd_verify_baseline(args) -> int:
    from .harbor_factory.baseline import TargetConfig, prepare_checkout, verify_baseline
    cfg = TargetConfig.load(args.target)
    if args.base_commit and args.base_commit != cfg.base_commit:
        print(f"refusing: {args.base_commit} is not the approved baseline {cfg.base_commit}")
        return 2
    checkout = prepare_checkout(cfg, Path(args.workspace).resolve() / "checkouts")
    record = verify_baseline(cfg, checkout)
    print(json.dumps(record.to_dict(), indent=2))
    return 0 if record.ok else 1


def cmd_inspect(args) -> int:
    from .harbor_factory.baseline import TargetConfig, prepare_checkout
    from .harbor_factory.repo_map import build_repo_map
    cfg = TargetConfig.load(args.target)
    checkout = prepare_checkout(cfg, Path(args.workspace).resolve() / "checkouts")
    repo = build_repo_map(str(checkout), cfg.package_dir, cfg.tests_dir)
    print(json.dumps(repo.summary(), indent=2))
    print(f"\npublic API ({len(repo.public_api)}): {', '.join(sorted(repo.public_api))}")
    return 0


def cmd_propose(args) -> int:
    from .harbor_factory.baseline import TargetConfig, prepare_checkout
    from .harbor_factory.catalog import generate_proposals
    from .harbor_factory.factory import implementation_check
    from .harbor_factory.repo_map import build_repo_map, upstream_api_identifiers
    from .harbor_factory.screening import screen
    cfg = TargetConfig.load(args.target)
    checkout = prepare_checkout(cfg, Path(args.workspace).resolve() / "checkouts")
    repo = build_repo_map(str(checkout), cfg.package_dir, cfg.tests_dir)
    up = upstream_api_identifiers(str(checkout), "refs/veriforge/upstream", cfg.package_dir)
    result = screen(generate_proposals(repo), repo, count=args.count, upstream_identifiers=up,
                    upstream_ref=cfg.upstream_ref,
                    implementation_check=implementation_check(str(checkout)))
    for d in result["decisions"]:
        print(f"{d.proposal_id:34} {d.status:9} {d.stage:17} {(d.score or 0):6.3f}  {d.reason}")
    print(f"\nfunnel: {result['funnel']}  complete: {result['complete']}")
    return 0 if result["complete"] else 1


def cmd_generate(args) -> int:
    from .harbor_factory.factory import run_factory
    print(f"VeriForge Harbor factory - {args.repository or args.target} @ "
          f"{args.base_commit or '(approved commit from config)'}\n")
    summary = run_factory(
        target=args.target, repository=args.repository, base_commit=args.base_commit,
        count=args.count, output=args.output, workspace=args.workspace, run_dir=args.run_dir,
        harbor_runs=not args.no_harbor_runs, mutation=not args.no_mutation,
        probe=not args.no_probe, provider_name=args.provider, model=args.model,
        on_event=_print_event)
    t = summary["totals"]
    print(f"\nrun {summary['run_id']} -> {summary['run_dir']}")
    print(json.dumps(t, indent=2))
    print(f"report: {summary['run_dir']}/REPORT.md")
    expected = args.count
    ok = t["tasks_built"] == expected and t["local_proof_ok"] == expected
    if not args.no_harbor_runs:
        ok = ok and t["tasks_fully_validated"] == expected
    return 0 if ok else 1


def cmd_lint(args) -> int:
    from .harbor_factory import harbor_cli
    dirs = _dataset_tasks(args.dataset, args.task)
    lint = harbor_cli.lint(dirs, select_all=args.all)
    loaded = harbor_cli.load_tasks(dirs)
    print(f"$ harbor {lint['command']}\nexit {lint['exit_code']}, findings: "
          f"{json.dumps(lint['findings'], indent=2)}")
    for entry in loaded:
        print(f"Harbor Task() loader: {'OK ' if entry['ok'] else 'FAIL'} {entry['path']} "
              f"{entry.get('name') or entry.get('error')}")
    return 0 if lint["exit_code"] == 0 and not lint["findings"] and all(e["ok"] for e in loaded) else 1


def cmd_run(args) -> int:
    from .harbor_factory import harbor_cli
    from datetime import datetime, timezone
    jobs = Path(args.jobs_dir).resolve()
    ok = True
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for tdir in _dataset_tasks(args.dataset, args.task):
        res = harbor_cli.run_agent(tdir.resolve(), args.agent, jobs, f"{tdir.name}-{args.agent}-{stamp}")
        trial = res["trials"][0] if res["trials"] else {}
        print(f"{tdir.name:44} agent={args.agent:7} reward={trial.get('reward')} "
              f"exception={trial.get('exception')} verifier={json.dumps(trial.get('verifier'))[:160]}")
        expected = {"nop": 0.0, "oracle": 1.0}.get(args.agent)
        if expected is not None:
            ok = ok and trial.get("reward") == expected and not trial.get("exception")
    return 0 if ok else 1


def cmd_replay(args) -> int:
    from .harbor_factory.replay import replay
    result = replay(Path(args.run) if args.run else _latest_run(), args.dataset,
                    harbor_runs=args.harbor, workspace=args.workspace)
    for row in result["tasks"]:
        print(f"{'REPRODUCED' if row['reproduced'] else 'MISMATCH':11} {row['task_id']:44} "
              f"package_sha256_match={row['package_sha256_match']} "
              f"baseline={row['baseline_reward']} reference={row['reference_reward']} "
              f"harbor={row.get('harbor')}")
    print(f"\nwrote {result['path']}")
    return 0 if all(r["reproduced"] for r in result["tasks"]) else 1


def cmd_report(args) -> int:
    run = Path(args.run) if args.run else _latest_run()
    print((run / "REPORT.md").read_text())
    return 0


def add_parser(sub) -> None:
    h = sub.add_parser("harbor", help="Harbor v0.25.x task factory (Click, approved baseline)")
    hs = h.add_subparsers(dest="harbor_command", required=True)

    def common(p, workspace=True):
        p.add_argument("--target", default="click", help="target config (configs/targets/)")
        if workspace:
            p.add_argument("--workspace", default=".work", help="scratch directory")

    p = hs.add_parser("doctor", help="check Harbor 0.25.x and Docker")
    p.set_defaults(func=cmd_doctor)

    p = hs.add_parser("verify-baseline", help="clone and verify the approved commit")
    common(p)
    p.add_argument("--base-commit")
    p.set_defaults(func=cmd_verify_baseline)

    p = hs.add_parser("inspect", help="static repository map of the target")
    common(p)
    p.set_defaults(func=cmd_inspect)

    p = hs.add_parser("propose", help="generate and screen feature proposals")
    common(p)
    p.add_argument("--count", type=int, default=5)
    p.set_defaults(func=cmd_propose)

    p = hs.add_parser("generate", help="full factory run producing Harbor task packages")
    common(p)
    add_generate_options(p)
    p.set_defaults(func=cmd_generate)

    p = hs.add_parser("lint", help="harbor lint + Harbor's TaskConfig loader")
    p.add_argument("--dataset", default=DEFAULT_DATASET)
    p.add_argument("--task")
    p.add_argument("--all", action="store_true", help="harbor lint --select ALL")
    p.set_defaults(func=cmd_lint)

    p = hs.add_parser("run", help="harbor run -a nop|oracle on dataset tasks")
    p.add_argument("--agent", default="oracle")
    p.add_argument("--dataset", default=DEFAULT_DATASET)
    p.add_argument("--task")
    p.add_argument("--jobs-dir", default=".work/harbor-jobs")
    p.set_defaults(func=cmd_run)

    p = hs.add_parser("replay", help="re-prove packaged tasks and compare with a run")
    p.add_argument("--run")
    p.add_argument("--dataset", default=DEFAULT_DATASET)
    p.add_argument("--workspace", default=".work")
    p.add_argument("--harbor", action="store_true", help="also repeat harbor nop/oracle runs")
    p.set_defaults(func=cmd_replay)

    p = hs.add_parser("report", help="print a run's REPORT.md")
    p.add_argument("--run")
    p.set_defaults(func=cmd_report)


def add_generate_options(p) -> None:
    p.add_argument("--repository", help="e.g. pallets/click (must match the target config)")
    p.add_argument("--base-commit", help="must equal the approved SHA in the target config")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--output", default=DEFAULT_DATASET)
    p.add_argument("--run-dir")
    p.add_argument("--provider", default="deterministic", choices=["deterministic", "anthropic"])
    p.add_argument("--model", default=os.environ.get("VERIFORGE_MODEL"))
    p.add_argument("--no-harbor-runs", action="store_true")
    p.add_argument("--no-mutation", action="store_true")
    p.add_argument("--no-probe", action="store_true")


if __name__ == "__main__":  # pragma: no cover
    sys.exit(1)
