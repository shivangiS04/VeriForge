#!/usr/bin/env python3
"""VeriForge verifier for Harbor tasks (runs inside the task's verifier container).

Inputs (uploaded by Harbor to /tests at verification time, never visible to the agent):
  fail_to_pass.json  pytest node ids of the new feature tests (must pass)
  pass_to_pass.json  pytest node ids of pre-existing upstream tests (must keep passing)
  test_*.py          the feature test module(s) referenced by fail_to_pass.json

Reward (written to /logs/verifier/reward.txt):
  * any pass_to_pass test not passing                  -> 0.0
  * all pass_to_pass pass, k of n fail_to_pass pass    -> k / n   (1.0 when k == n)
  * environment failure (pytest unusable, manifests
    invalid, internal pytest error)                    -> NO reward file, exit code 3,
                                                           so Harbor records no reward
Everything else (assertion failures, collection errors caused by the candidate's code,
timeouts, a package that no longer imports) is the candidate's responsibility and is
scored, never excused.

Detailed per-test results go to /logs/verifier/results.json; raw pytest output goes to
/logs/verifier/{pass_to_pass,fail_to_pass}.log.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TESTS_DIR = Path(os.environ.get("VF_TESTS_DIR", "/tests"))
REPO_DIR = Path(os.environ.get("VF_REPO_DIR", "/app"))
LOGS_DIR = Path(os.environ.get("VF_LOGS_DIR", "/logs/verifier"))
SUITE_TIMEOUT = int(os.environ.get("VF_SUITE_TIMEOUT", "900"))
ENVIRONMENT_FAILURE = 3


class EnvironmentFailure(Exception):
    pass


def _load_manifest(name):
    path = TESTS_DIR / name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EnvironmentFailure(f"cannot read {name}: {exc}")
    if (not isinstance(data, list) or not all(isinstance(x, str) and "::" in x for x in data)
            or len(set(data)) != len(data)):
        raise EnvironmentFailure(f"{name} must be a JSON list of unique pytest node ids")
    return data


def _files(node_ids):
    out = []
    for node_id in node_ids:
        path = node_id.split("::", 1)[0]
        if path not in out:
            out.append(path)
    return out


def _source_fingerprint():
    digest = hashlib.sha256()
    root = REPO_DIR / "src"
    for path in sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        digest.update(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _git_head():
    try:
        return subprocess.run(["git", "-C", str(REPO_DIR), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=30).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _run_suite(label, node_ids):
    report_path = LOGS_DIR / f"{label}_report.json"
    log_path = LOGS_DIR / f"{label}.log"
    report_path.unlink(missing_ok=True)
    targets = _files(node_ids)
    cmd = [sys.executable, "-m", "pytest", "-p", "vf_report", "-p", "no:cacheprovider",
           "--continue-on-collection-errors", "-rfE", "--color=no", "--tb=short", "-q",
           *targets]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(TESTS_DIR)
    env["VF_REPORT_PATH"] = str(report_path)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.time()
    timed_out = False
    try:
        proc = subprocess.run(cmd, cwd=REPO_DIR, env=env, capture_output=True, text=True,
                              timeout=SUITE_TIMEOUT)
        exit_code, output = proc.returncode, proc.stdout + proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = None
        output = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        output += f"\n[veriforge] suite timed out after {SUITE_TIMEOUT}s\n"
    duration = round(time.time() - started, 2)
    log_path.write_text("$ " + " ".join(cmd) + "\n\n" + output, encoding="utf-8")

    if timed_out:
        outcomes = {node_id: "timeout" for node_id in node_ids}
        collect_errors = []
    else:
        if exit_code in (3, 4):
            raise EnvironmentFailure(f"{label}: pytest exited with {exit_code} "
                                     "(internal or usage error); see " + log_path.name)
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise EnvironmentFailure(f"{label}: pytest produced no report (exit {exit_code})")
        observed = report.get("tests", {})
        outcomes = {node_id: observed.get(node_id, "not-run") for node_id in node_ids}
        collect_errors = report.get("collect_errors", [])

    passed = sum(1 for o in outcomes.values() if o == "passed")
    return {
        "label": label,
        "command": cmd,
        "targets": targets,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_s": duration,
        "expected": len(node_ids),
        "passed": passed,
        "not_passed": len(node_ids) - passed,
        "outcomes": outcomes,
        "collect_errors": collect_errors,
        "log": log_path.name,
    }


def _install_feature_tests(fail_to_pass):
    for rel in _files(fail_to_pass):
        source = TESTS_DIR / Path(rel).name
        if not source.is_file():
            raise EnvironmentFailure(f"feature test module {source} is missing")
        target = REPO_DIR / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def grade():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    reward_path = LOGS_DIR / "reward.txt"
    reward_path.unlink(missing_ok=True)
    results = {"verifier": "veriforge-grade/2", "repository_dir": str(REPO_DIR),
               "git_head": _git_head(), "graded_source_sha256": None}

    fail_to_pass = _load_manifest("fail_to_pass.json")
    pass_to_pass = _load_manifest("pass_to_pass.json")
    if not fail_to_pass:
        raise EnvironmentFailure("fail_to_pass.json is empty")

    probe = subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True,
                           text=True, timeout=120)
    if probe.returncode != 0:
        raise EnvironmentFailure("pytest is not importable: " + probe.stderr[-500:])

    results["graded_source_sha256"] = _source_fingerprint()
    _install_feature_tests(fail_to_pass)

    package = subprocess.run([sys.executable, "-c", "import click, click.testing"],
                             cwd=REPO_DIR, capture_output=True, text=True, timeout=120)
    results["package_importable"] = package.returncode == 0
    if package.returncode != 0:
        # The candidate's code no longer imports: every test fails. This is scored.
        results["package_import_error"] = package.stderr[-2000:]
        results["pass_to_pass"] = {"expected": len(pass_to_pass), "passed": 0}
        results["fail_to_pass"] = {"expected": len(fail_to_pass), "passed": 0}
        reward = 0.0
    else:
        p2p = _run_suite("pass_to_pass", pass_to_pass)
        f2p = _run_suite("fail_to_pass", fail_to_pass)
        results["pass_to_pass"] = p2p
        results["fail_to_pass"] = f2p
        if p2p["not_passed"]:
            reward = 0.0
            rule = "regression: a pass_to_pass test did not pass"
        elif f2p["not_passed"] == 0:
            reward = 1.0
            rule = "all fail_to_pass and pass_to_pass tests passed"
        elif f2p["passed"] == 0:
            reward = 0.0
            rule = "no fail_to_pass test passed (feature absent), no regressions"
        else:
            reward = f2p["passed"] / f2p["expected"]
            rule = "partial: share of fail_to_pass tests passing, no regressions"
        results["rule"] = rule

    results["reward"] = reward
    (LOGS_DIR / "results.json").write_text(json.dumps(results, indent=1, sort_keys=True),
                                          encoding="utf-8")
    reward_path.write_text(f"{round(reward, 6)}\n", encoding="utf-8")
    print(f"[veriforge] reward={round(reward, 6)} "
          f"fail_to_pass={results['fail_to_pass']['passed']}/{results['fail_to_pass']['expected']} "
          f"pass_to_pass={results['pass_to_pass']['passed']}/{results['pass_to_pass']['expected']}")
    return 0


def main():
    try:
        return grade()
    except EnvironmentFailure as exc:
        (LOGS_DIR / "reward.txt").unlink(missing_ok=True)
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        (LOGS_DIR / "environment_failure.txt").write_text(str(exc) + "\n", encoding="utf-8")
        print(f"[veriforge] ENVIRONMENT FAILURE (no reward written): {exc}", file=sys.stderr)
        return ENVIRONMENT_FAILURE


if __name__ == "__main__":
    sys.exit(main())
