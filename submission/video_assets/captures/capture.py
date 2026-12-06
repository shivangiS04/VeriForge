"""Run the real commands shown in the video's terminal scenes and store their output.

Each capture is {"cmd": <command as displayed>, "out": <stdout+stderr>}. Local machine paths
are redacted (<workspace>, <checkout>, <repo>); nothing else is edited.
Run from the repository root:  python3 submission/video_assets/captures/capture.py <scratch-workspace>
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path.cwd()
WS = sys.argv[1]
OUT = Path(__file__).parent
RUN = "runs/harbor/harbor_20261206T154213Z_57d9ac6c"
JOBS = f"{RUN}/harbor-jobs"
CHECKOUT = f"{WS}/checkouts/click-57d9ac6c2cf7"

def trial(job):
    d = ROOT / JOBS / job
    return next(p for p in d.iterdir() if p.is_dir()).relative_to(ROOT).as_posix()

def red(s):
    for a, b in ((CHECKOUT, "<checkout>"), (WS, "<workspace>"), (str(ROOT), "<repo>"), (os.path.expanduser("~"), "~")):
        s = s.replace(a, b)
    return s

def run(name, shell_cmd, shown):
    p = subprocess.run(shell_cmd, shell=True, capture_output=True, text=True)
    out = red(p.stdout + p.stderr)
    (OUT / f"{name}.json").write_text(json.dumps({"cmd": shown, "out": out, "exit": p.returncode}, indent=1))
    print(name, p.returncode, len(out.splitlines()), "lines")

run("verify_baseline", f"python3 -m veriforge harbor verify-baseline --workspace {WS}",
    "python3 -m veriforge harbor verify-baseline")
run("rev_parse", f"git -C {CHECKOUT} rev-parse HEAD", "git -C <checkout> rev-parse HEAD")
run("describe", f"git -C {CHECKOUT} log -1 --format='%h %s'", "git -C <checkout> log -1 --format='%h %s'")
run("upstream_suite", f"tail -n 1 {RUN}/logs/baseline_upstream_suite.log", "tail -n 1 logs/baseline_upstream_suite.log")
run("inspect", f"python3 -m veriforge harbor inspect --workspace {WS}", "python3 -m veriforge harbor inspect")
run("propose", f"python3 -m veriforge harbor propose --workspace {WS}", "python3 -m veriforge harbor propose")
for kind in ("nop", "oracle"):
    job = f"click-feature-001-command-aliases-{kind}"
    t = trial(job)
    short = t.split("/")[-1]
    run(f"{kind}_cli", f"cat {JOBS}/{job}/harbor_cli_output.log", f"cat harbor-jobs/{job}/harbor_cli_output.log")
    run(f"{kind}_stdout", f"cat {t}/verifier/test-stdout.txt", f"cat {short}/verifier/test-stdout.txt")
    run(f"{kind}_reward", f"cat {t}/verifier/reward.txt", f"cat {short}/verifier/reward.txt")
    run(f"{kind}_f2p", f"tail -n 3 {t}/verifier/fail_to_pass.log", f"tail -n 3 {short}/verifier/fail_to_pass.log")
    if kind == "nop":
        run("nop_err", f"grep -m1 '^E ' {t}/verifier/fail_to_pass.log", f"grep -m1 '^E ' {short}/verifier/fail_to_pass.log")
    else:
        run("oracle_agent", f"cat {t}/agent/oracle.txt", f"cat {short}/agent/oracle.txt")
    run(f"{kind}_p2p", f"tail -n 1 {t}/verifier/pass_to_pass.log", f"tail -n 1 {short}/verifier/pass_to_pass.log")
# rewards Harbor recorded for all ten required runs (result.json written by Harbor)
run("all_rewards", f"python3 {OUT}/harbor_rewards.py {JOBS}", "python3 harbor_rewards.py harbor-jobs/")
run("pytest", "python3 -m pytest tests -o addopts='' -q -p no:cacheprovider -W ignore 2>&1 | tail -n 2",
    "python3 -m pytest tests -q")
