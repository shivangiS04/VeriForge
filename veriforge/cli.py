"""VeriForge command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .evaluate import evaluate_candidate, load_challenge_dir, replay_challenge
from .generate import RUNS_DIR, absolute_source, run_pipeline
from .ingest import ingest
from .providers import provider_status
from .recipes import all_recipes

DEFAULT_SOURCE = str(Path(__file__).resolve().parent.parent / "fixtures" / "shopcart")


def _print_event(event):
    stage = event.get("stage", "?")
    status = event.get("status", "")
    extra = {k: v for k, v in event.items() if k not in ("stage", "status", "at", "summary")}
    detail = " ".join(f"{k}={v}" for k, v in extra.items())
    print(f"  [{stage:<18}] {status:<8} {detail}"[:200], flush=True)


def cmd_ingest(args) -> int:
    ctx = ingest(args.source)
    print(json.dumps(ctx.summary(), indent=2))
    print(f"\nmodules ({len(ctx.source_modules())}):")
    for m in ctx.source_modules():
        syms = ", ".join(s.name for s in m.symbols[:6])
        print(f"  {m.path:<34} {m.loc:>4} LOC  {len(m.symbols):>2} symbols  {syms}")
    print(f"\nroutes ({len(ctx.routes)}):")
    for r in ctx.routes:
        print(f"  {r.http_method:<7} {r.http_path:<36} -> {r.path}::{r.name}")
    print(f"\nskipped during ingestion: {ctx.skipped}")
    return 0


def cmd_recipes(args) -> int:
    ctx = ingest(args.source) if args.source else None
    print(f"{'recipe':<24} {'category':<22} {'difficulty':<10} applicable")
    for r in all_recipes():
        state = "-"
        missing = []
        if ctx is not None:
            bound = r.bind(ctx) is not None
            missing = r.missing_requirements(ctx)
            state = "yes" if bound else "no"
        print(f"{r.recipe_id:<24} {r.category:<22} {r.difficulty:<10} {state}")
        for problem in missing:
            print(f"{'':<24} - {problem}")
    if ctx is not None:
        bound = sum(1 for r in all_recipes() if r.bind(ctx))
        print(f"\n{bound}/{len(all_recipes())} recipes bind to {ctx.name}. A recipe that "
              f"cannot bind is skipped, never guessed at.")
    return 0


def cmd_providers(args) -> int:
    print(json.dumps(provider_status(), indent=2))
    return 0


def cmd_generate(args) -> int:
    if args.format == "harbor":
        from .harbor_cli_commands import cmd_generate as harbor_generate
        if args.source != DEFAULT_SOURCE:
            raise SystemExit("--format harbor takes --repository/--base-commit, not a source path")
        args.target = "click"
        return harbor_generate(args)
    print(f"VeriForge {__version__} - generating challenges from {args.source}\n")
    manifest = run_pipeline(
        source=args.source,
        out_dir=args.out,
        provider_name=args.provider,
        model=args.model,
        recipes=args.recipe or None,
        limit=args.limit,
        repeats=args.repeats,
        timeout=args.timeout,
        validate=not args.no_validate,
        on_event=_print_event,
    )
    t = manifest["totals"]
    print(f"\nrun: {manifest['run_id']}  ->  {manifest['run_dir']}")
    print(f"generated {t['tasks_generated']}, validated {t['tasks_validated']}, "
          f"rejected {t['tasks_rejected']}, test fns {t['acceptance_test_functions']} "
          f"({t['acceptance_test_cases']} cases), "
          f"baseline failures {t['baseline_failures_confirmed']}, "
          f"regression tests re-run {t['regression_tests_rerun']}")
    print(f"variation: mean similarity {manifest['variation']['mean_similarity']}, "
          f"{manifest['variation']['distinct_categories']} categories, "
          f"{len(manifest['variation']['near_duplicate_pairs'])} near-duplicates")
    for c in manifest["challenges"]:
        print(f"  {c['verdict']:<10} {c['task_id']:<34} q={c['quality_score']:<6} "
              f"{c['category']:<22} {c['title'][:52]}")
    print(f"\nreport: {manifest['run_dir']}/REPORT.md")
    return 0 if t["tasks_validated"] > 0 else 1


def _latest_run() -> str:
    runs = sorted([p for p in RUNS_DIR.glob("run_*") if (p / "manifest.json").exists()])
    if not runs:
        raise SystemExit("no runs found - run `veriforge generate` first")
    return str(runs[-1])


def cmd_runs(args) -> int:
    for p in sorted(RUNS_DIR.glob("run_*")):
        mf = p / "manifest.json"
        if not mf.exists():
            continue
        m = json.loads(mf.read_text())
        print(f"{m['run_id']}  {m['source']['name']:<14} "
              f"generated={m['totals']['tasks_generated']} "
              f"validated={m['totals']['tasks_validated']} "
              f"created={m['created_at']}")
    return 0


def cmd_report(args) -> int:
    run_dir = Path(args.run or _latest_run())
    print((run_dir / "REPORT.md").read_text())
    return 0


def cmd_replay(args) -> int:
    run_dir = Path(args.run or _latest_run())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    repo_root = args.source or absolute_source(manifest["source"]["resolved_root"])
    task_ids = [args.task] if args.task else [c["task_id"] for c in manifest["challenges"]]
    results = []
    ok = True
    for tid in task_ids:
        challenge = load_challenge_dir(str(run_dir), tid)
        res = replay_challenge(repo_root, challenge, timeout=args.timeout)
        results.append(res)
        ok = ok and res["evidence_reproduced"]
        print(f"{'REPRODUCED' if res['evidence_reproduced'] else 'NOT REPRODUCED':<16} {tid}  "
              f"hash_match={res['content_hash_matches']} "
              f"baseline_failures={res['baseline_failures']} "
              f"reference_passed={res['reference_passed']} "
              f"regression_passed={res['regression_passed']} "
              f"({res['duration_s']}s)")
        for note in res["notes"]:
            print(f"    note: {note}")
    out = run_dir / "replay_report.json"
    out.write_text(json.dumps({"replays": results}, indent=2))
    print(f"\nwrote {out}")
    return 0 if ok else 1


def cmd_evaluate(args) -> int:
    run_dir = Path(args.run or _latest_run())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    repo_root = args.source or absolute_source(manifest["source"]["resolved_root"])
    challenge = load_challenge_dir(str(run_dir), args.task)
    result = evaluate_candidate(
        repo_root=repo_root,
        challenge=challenge,
        solution_dir=args.solution_dir,
        diff_path=args.diff,
        timeout=args.timeout,
        label=args.label,
    )
    print(json.dumps({k: v for k, v in result.items() if k != "diagnostics"}, indent=2))
    if result["overall"] != "PASS":
        print("\nfailing tests:")
        for f in result["diagnostics"]["failing_tests"]:
            print(f"  {f['name']}: {f['message'].splitlines()[0][:160] if f['message'] else ''}")
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2))
        print(f"\nwrote {args.out}")
    return 0 if result["overall"] == "PASS" else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="veriforge",
        description="VeriForge - autonomous, verification-first coding challenge factory",
    )
    p.add_argument("--version", action="version", version=f"veriforge {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("ingest", help="analyse a repository and print its context")
    s.add_argument("source", nargs="?", default=DEFAULT_SOURCE)
    s.set_defaults(func=cmd_ingest)

    s = sub.add_parser("recipes", help="list recipes and whether they match a repository")
    s.add_argument("source", nargs="?", default=DEFAULT_SOURCE)
    s.set_defaults(func=cmd_recipes)

    s = sub.add_parser("providers", help="show generation provider availability")
    s.set_defaults(func=cmd_providers)

    s = sub.add_parser("generate", help="run the full factory pipeline")
    s.add_argument("source", nargs="?", default=DEFAULT_SOURCE)
    s.add_argument("--out", help="output directory (default runs/<run_id>)")
    s.add_argument("--provider", default="deterministic",
                   choices=["deterministic", "anthropic"])
    s.add_argument("--model", help="model id for a live provider")
    s.add_argument("--recipe", action="append", help="restrict to a recipe (repeatable)")
    s.add_argument("--limit", type=int, help="stop after N generated tasks")
    s.add_argument("--repeats", type=int, default=2,
                   help="acceptance runs per task for the determinism check")
    s.add_argument("--timeout", type=int, default=180, help="per-suite timeout in seconds")
    s.add_argument("--no-validate", action="store_true",
                   help="skip execution validation (artefacts only)")
    s.add_argument("--format", default="challenge", choices=["challenge", "harbor"],
                   help="challenge: the original offline pipeline (default); harbor: Harbor "
                        "v0.25.x feature tasks from the approved Click baseline")
    s.add_argument("--repository", help="--format harbor: target repository, e.g. pallets/click")
    s.add_argument("--base-commit", help="--format harbor: the approved 40-character SHA")
    s.add_argument("--count", type=int, default=5, help="--format harbor: tasks to produce")
    s.add_argument("--output", default="datasets/veriforge",
                   help="--format harbor: dataset directory")
    s.add_argument("--workspace", default=".work", help="--format harbor: scratch directory")
    s.add_argument("--run-dir", help="--format harbor: evidence directory")
    s.add_argument("--no-harbor-runs", action="store_true")
    s.add_argument("--no-mutation", action="store_true")
    s.add_argument("--no-probe", action="store_true")
    s.set_defaults(func=cmd_generate)

    from .harbor_cli_commands import add_parser as add_harbor_parser
    add_harbor_parser(sub)

    s = sub.add_parser("runs", help="list stored runs")
    s.set_defaults(func=cmd_runs)

    s = sub.add_parser("report", help="print a run's markdown report")
    s.add_argument("--run", help="run directory (default: latest)")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("replay", help="re-execute stored challenge artefacts")
    s.add_argument("--run", help="run directory (default: latest)")
    s.add_argument("--task", help="single task id (default: all in the run)")
    s.add_argument("--source", help="repository to replay against (default: the recorded one)")
    s.add_argument("--timeout", type=int, default=180)
    s.set_defaults(func=cmd_replay)

    s = sub.add_parser("evaluate", help="run a challenge's hidden suite against a candidate")
    s.add_argument("task", help="task id")
    s.add_argument("--run", help="run directory (default: latest)")
    s.add_argument("--solution-dir", help="a complete modified copy of the repository")
    s.add_argument("--diff", help="a unified diff against the pinned baseline")
    s.add_argument("--source", help="baseline repository (default: the recorded one)")
    s.add_argument("--label", default="candidate")
    s.add_argument("--out", help="write the full JSON result here")
    s.add_argument("--timeout", type=int, default=180)
    s.set_defaults(func=cmd_evaluate)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
