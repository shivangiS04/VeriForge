#!/usr/bin/env python3
"""Print the RAW pytest output behind one challenge's validation claim.

Nothing here is summarised or reformatted: the three pytest runs below are the actual
subprocess output, produced live in isolated snapshots of the pinned repository.

    python3 scripts/prove_one_challenge.py [TASK_ID] [--run RUN_DIR]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from veriforge.evaluate import load_challenge_dir            # noqa: E402
from veriforge.generate import RUNS_DIR, absolute_source     # noqa: E402
from veriforge.patching import apply_patch                   # noqa: E402
from veriforge.validate import SNAPSHOT_EXCLUDES, _clean_env  # noqa: E402

DEFAULT_TASK = "VF-INVENTORY-OVERSELL-6ee11f60"


def banner(text: str) -> None:
    print(f"\n\033[1m{text}\033[0m\n" + "=" * len(text))


def run(workdir: str, targets, label: str) -> int:
    cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"] + list(targets)
    print(f"$ cd <snapshot> && {' '.join(['python', '-m', 'pytest', '-p', 'no:cacheprovider'] + list(targets))}\n")
    proc = subprocess.run(cmd, cwd=workdir, env=_clean_env(),
                          capture_output=True, text=True, timeout=300)
    print(proc.stdout.rstrip())
    if proc.stderr.strip():
        print(proc.stderr.rstrip())
    print(f"\n[{label}] pytest exit code: {proc.returncode}")
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("task", nargs="?", default=DEFAULT_TASK)
    ap.add_argument("--run", help="run directory (default: latest)")
    args = ap.parse_args()

    run_dir = Path(args.run) if args.run else sorted(
        p for p in RUNS_DIR.glob("run_*") if (p / "manifest.json").exists())[-1]
    challenge = load_challenge_dir(str(run_dir), args.task)
    import json
    manifest = json.loads((run_dir / "manifest.json").read_text())
    repo = absolute_source(manifest["source"]["resolved_root"])

    print(f"task        : {args.task}")
    print(f"run         : {run_dir.name}")
    print(f"repository  : {manifest['source']['resolved_root']} "
          f"@ {str(manifest['source']['git_commit'])[:12]}")
    print(f"content hash: {manifest['source']['content_hash'][:32]}...")

    work = tempfile.mkdtemp(prefix="vf-prove-")
    try:
        base = Path(work) / "baseline"
        shutil.copytree(repo, base, ignore=SNAPSHOT_EXCLUDES)
        ref = Path(work) / "reference"
        shutil.copytree(repo, ref, ignore=SNAPSHOT_EXCLUDES)

        tests_rel = challenge["tests_install_path"]

        def install(snapshot: Path) -> None:
            target = snapshot / tests_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(challenge["tests_source"])

        banner("1. The repository's OWN suite on the untouched baseline (must be green)")
        rc_base_suite = run(str(base), [], "baseline suite")

        banner("2. The generated acceptance suite on the UNTOUCHED baseline (must FAIL)")
        install(base)
        rc_base = run(str(base), [tests_rel], "baseline acceptance")

        banner("3. Applying the stored reference patch")
        touched = apply_patch(str(ref), challenge["patch_ops"])
        print("files changed by the reference solution: " + ", ".join(touched))

        banner("4. The repository's OWN suite against the reference (no regressions)")
        rc_regr = run(str(ref), [], "reference regression")

        banner("5. The generated acceptance suite on the REFERENCE (must PASS)")
        install(ref)
        rc_ref = run(str(ref), [tests_rel], "reference acceptance")

        banner("Verdict")
        ok = rc_base_suite == 0 and rc_base != 0 and rc_ref == 0 and rc_regr == 0
        print(f"  baseline suite green        : {rc_base_suite == 0}")
        print(f"  acceptance FAILS on baseline: {rc_base != 0}")
        print(f"  acceptance PASSES on ref    : {rc_ref == 0}")
        print(f"  no regressions              : {rc_regr == 0}")
        print(f"\n  {'PROVEN' if ok else 'NOT PROVEN'} - from raw pytest exit codes above.")
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
