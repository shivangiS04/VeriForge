"""Mandatory Validation Engine.

Every challenge is proved by execution, never by assertion of an LLM. For each task:

  1. snapshot the repository into an isolated temporary workspace
  2. run the pre-existing suite on the untouched snapshot (baseline health)
  3. drop the generated acceptance tests onto the untouched snapshot and prove that at
     least one of them FAILS - the requested behaviour really is absent
  4. snapshot again, apply the reference patch, and prove the pre-existing suite still
     passes (no regression)
  5. run the generated acceptance tests against the reference and prove they ALL pass
  6. run them a second time and compare per-test outcomes to prove determinism

Isolation note: snapshots are separate temporary directories and every command runs as a
subprocess with a timeout, a scrubbed environment and a fixed working directory. This is
process-level isolation, not a security sandbox - see README "Known limitations".
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .models import Challenge, RepoContext, SuiteResult, TestOutcome, ValidationResult
from .patching import PatchError, apply_patch

SNAPSHOT_EXCLUDES = shutil.ignore_patterns(
    ".git", "__pycache__", "*.pyc", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "node_modules", ".venv", "venv", ".tox", "dist", "build", "htmlcov", ".veriforge",
    "runs", "*.sqlite", "*.db",
)

SCRUBBED_ENV_KEYS = (
    "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "AWS_SECRET_ACCESS_KEY", "AWS_ACCESS_KEY_ID",
    "GITHUB_TOKEN", "GH_TOKEN", "AZURE_OPENAI_API_KEY", "GOOGLE_API_KEY", "HF_TOKEN",
    "SSH_AUTH_SOCK", "NETRC",
)

# Credential-shaped variable NAMES are removed too, so an unlisted provider's key is
# not handed to generated or candidate code. This is a denylist on a real environment,
# not an allowlist in a sandbox - see README "Known limitations".
SECRET_NAME_RE = re.compile(
    r"(API_?KEY|_KEY$|^KEY$|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PRIVATE_KEY|"
    r"ACCESS_KEY|SESSION_KEY|AUTH)",
    re.IGNORECASE,
)

# Messages that mean "the environment is broken", not "the code is wrong".
ENV_ERROR_PATTERNS = (
    "No module named 'pytest'",
    "error: unrecognized arguments",
    "INTERNALERROR",
    "ERROR: file or directory not found",
    "ERROR: not found:",
)

FIXTURE_ERROR_RE = re.compile(r"fixture '([^']+)' not found")


def make_snapshot(root: str, workdir: str, label: str) -> str:
    """Copy `root` into an isolated directory under `workdir`."""
    dest = Path(workdir) / label
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(root, dest, ignore=SNAPSHOT_EXCLUDES, symlinks=False)
    return str(dest)


def _clean_env() -> Dict[str, str]:
    env = {
        k: v for k, v in os.environ.items()
        if k not in SCRUBBED_ENV_KEYS and not SECRET_NAME_RE.search(k)
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONHASHSEED"] = "0"
    env["PYTHONPATH"] = ""
    env["VERIFORGE_SANDBOX"] = "1"
    env.pop("PYTEST_ADDOPTS", None)
    return env


def _display_command(cmd: List[str]) -> List[str]:
    """The executed command, with the absolute interpreter path and the temporary
    report path replaced by stable placeholders so stored artefacts stay portable."""
    out = []
    for c in cmd:
        if c == sys.executable:
            out.append("python")
        elif c.startswith("--junitxml"):
            out.append("--junitxml=<tmp>")
        else:
            out.append(c)
    return out


def _parse_junit(xml_path: Path) -> List[TestOutcome]:
    if not xml_path.exists():
        return []
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return []
    outcomes: List[TestOutcome] = []
    for case in tree.iter("testcase"):
        name = case.get("name", "?")
        classname = (case.get("classname") or "").split(".")[-1]
        full = f"{classname}::{name}" if classname else name
        status, message = "passed", ""
        for tag, st in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
            node = case.find(tag)
            if node is not None:
                status = st
                message = (node.get("message") or node.text or "")[:600]
                break
        outcomes.append(TestOutcome(
            name=full, status=status, message=message,
            duration_s=round(float(case.get("time") or 0.0), 4),
        ))
    return outcomes


def run_pytest(
    workdir: str,
    label: str,
    targets: Sequence[str] = (),
    timeout: int = 180,
) -> SuiteResult:
    """Run pytest inside `workdir`, returning a parsed SuiteResult.

    The suite runs under `sys.executable` - the very interpreter running VeriForge -
    rather than whatever `python3` happens to resolve to on PATH. Inside a virtualenv
    those are different interpreters with different installed packages, which would
    silently validate against the wrong environment and make the run manifest's
    recorded pytest version wrong.
    """
    report = Path(tempfile.mkdtemp(prefix="vf-junit-")) / "report.xml"
    cmd = [
        sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q",
        f"--junitxml={report}",
    ] + list(targets)
    started = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=workdir, env=_clean_env(), capture_output=True, text=True,
            timeout=timeout,
        )
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or b"").decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = "TIMEOUT"
        code, timed_out = 124, True
    duration = round(time.time() - started, 3)

    outcomes = _parse_junit(report)
    shutil.rmtree(report.parent, ignore_errors=True)
    combined = f"{stdout}\n{stderr}"

    result = SuiteResult(
        label=label,
        command=_display_command(cmd),
        exit_code=code,
        duration_s=duration,
        passed=sum(1 for o in outcomes if o.status == "passed"),
        failed=sum(1 for o in outcomes if o.status == "failed"),
        errors=sum(1 for o in outcomes if o.status == "error"),
        skipped=sum(1 for o in outcomes if o.status == "skipped"),
        outcomes=outcomes,
        stdout_tail=combined[-4000:],
    )

    # Classify environment failures so they are never reported as test evidence.
    if timed_out:
        result.environment_failure = True
        result.note = f"pytest exceeded the {timeout}s timeout"
    elif not outcomes and code != 0:
        result.environment_failure = True
        result.note = "pytest produced no test results"
    elif any(pat in combined for pat in ENV_ERROR_PATTERNS):
        result.environment_failure = True
        result.note = "pytest reported a harness/collection problem"
    else:
        missing = FIXTURE_ERROR_RE.search(combined)
        if missing:
            result.environment_failure = True
            result.note = f"generated tests require an unavailable fixture: {missing.group(1)!r}"
    return result


def _write_tests(snapshot: str, challenge: Challenge) -> None:
    target = Path(snapshot) / challenge.tests.path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(challenge.tests.source)


def validate_challenge(
    ctx: RepoContext,
    challenge: Challenge,
    workdir: Optional[str] = None,
    repeats: int = 2,
    timeout: int = 180,
    keep_workspace: bool = False,
) -> ValidationResult:
    """Execute the full validation sequence for one challenge."""
    tid = challenge.spec.task_id
    owns_workdir = workdir is None
    workdir = workdir or tempfile.mkdtemp(prefix="vf-validate-")
    started = time.time()
    res = ValidationResult(task_id=tid, verdict="REJECTED")
    checks: Dict[str, bool] = {}

    try:
        # -- 1/2: baseline health -----------------------------------------
        base = make_snapshot(ctx.root, workdir, f"{tid}-baseline")
        res.baseline_suite = run_pytest(base, "baseline_existing_suite", timeout=timeout)
        res.commands.append(res.baseline_suite.command)
        if res.baseline_suite.environment_failure:
            res.verdict = "ENVIRONMENT_ERROR"
            res.reasons.append(
                f"pre-existing suite could not be executed: {res.baseline_suite.note}"
            )
            res.checks = checks
            return res
        checks["baseline_suite_green"] = res.baseline_suite.failed == 0 and res.baseline_suite.errors == 0
        baseline_statuses = res.baseline_suite.status_map()

        # -- 3: acceptance tests must fail on the untouched repository ----
        _write_tests(base, challenge)
        res.baseline_acceptance = run_pytest(
            base, "baseline_acceptance_tests", [challenge.tests.path], timeout=timeout
        )
        res.commands.append(res.baseline_acceptance.command)
        if res.baseline_acceptance.environment_failure:
            res.verdict = "ENVIRONMENT_ERROR"
            res.reasons.append(
                f"generated tests could not be executed on the baseline: "
                f"{res.baseline_acceptance.note}"
            )
            res.checks = checks
            return res

        res.failing_on_baseline = [
            o.name for o in res.baseline_acceptance.outcomes if o.status in ("failed", "error")
        ]
        checks["baseline_fails_as_expected"] = len(res.failing_on_baseline) > 0
        checks["baseline_not_already_satisfied"] = len(res.failing_on_baseline) > 0
        if not res.failing_on_baseline:
            res.reasons.append(
                "no generated test fails on the unmodified repository - the requested "
                "behaviour is already present, so the task is not a real challenge"
            )

        # -- 4: reference snapshot, patch, regression ---------------------
        ref = make_snapshot(ctx.root, workdir, f"{tid}-reference")
        try:
            apply_patch(ref, challenge.patch)
            checks["reference_patch_applies"] = True
        except PatchError as exc:
            checks["reference_patch_applies"] = False
            res.reasons.append(f"reference patch does not apply: {exc}")
            res.checks = checks
            return res

        res.reference_regression = run_pytest(ref, "reference_existing_suite", timeout=timeout)
        res.commands.append(res.reference_regression.command)
        if res.reference_regression.environment_failure:
            wiped = (baseline_statuses and not res.reference_regression.outcomes)
            if wiped:
                # The baseline had a collectable suite and the reference has none: the
                # patch destroyed the suite. That is a rejection, not a toolchain fault.
                checks["no_regressions"] = False
                checks["no_pre_existing_tests_removed"] = False
                res.reasons.append(
                    f"reference implementation removed the entire pre-existing suite "
                    f"({len(baseline_statuses)} test(s) collected on the baseline, 0 on the "
                    f"reference)"
                )
                res.verdict = "REJECTED"
            else:
                res.verdict = "ENVIRONMENT_ERROR"
                res.reasons.append(
                    f"pre-existing suite could not be executed against the reference: "
                    f"{res.reference_regression.note}"
                )
            res.checks = checks
            return res

        reference_statuses = res.reference_regression.status_map()
        baseline_passing = {n for n, st in baseline_statuses.items() if st == "passed"}
        regressed = sorted(
            n for n in baseline_passing
            if reference_statuses.get(n) in ("failed", "error")
        )
        # A test that passed on the baseline and is simply GONE from the reference run is
        # also a regression: deleting, renaming or neutering an inconvenient test must
        # never be a way to satisfy "no regressions".
        vanished = sorted(n for n in baseline_passing if n not in reference_statuses)
        checks["no_regressions"] = not regressed
        checks["no_pre_existing_tests_removed"] = not vanished
        if regressed:
            res.reasons.append(
                f"reference implementation regresses {len(regressed)} pre-existing test(s): "
                + ", ".join(regressed[:5])
            )
        if vanished:
            res.reasons.append(
                f"reference implementation removed {len(vanished)} pre-existing test(s) that "
                f"passed on the baseline: " + ", ".join(vanished[:5])
            )

        # -- 5: acceptance tests must all pass on the reference -----------
        _write_tests(ref, challenge)
        res.reference_acceptance = run_pytest(
            ref, "reference_acceptance_tests", [challenge.tests.path], timeout=timeout
        )
        res.commands.append(res.reference_acceptance.command)
        if res.reference_acceptance.environment_failure:
            res.verdict = "ENVIRONMENT_ERROR"
            res.reasons.append(
                f"generated tests could not be executed against the reference: "
                f"{res.reference_acceptance.note}"
            )
            res.checks = checks
            return res

        unmet = [
            o.name for o in res.reference_acceptance.outcomes
            if o.status in ("failed", "error")
        ]
        checks["reference_passes_acceptance"] = not unmet and res.reference_acceptance.passed > 0
        if unmet:
            res.reasons.append(
                f"reference implementation fails {len(unmet)} acceptance test(s): "
                + ", ".join(unmet[:5])
            )

        # -- 6: determinism -----------------------------------------------
        if repeats > 1:
            res.repeat_acceptance = run_pytest(
                ref, "reference_acceptance_tests_repeat", [challenge.tests.path], timeout=timeout
            )
            res.commands.append(res.repeat_acceptance.command)
            res.deterministic = (
                res.repeat_acceptance.status_map() == res.reference_acceptance.status_map()
                and not res.repeat_acceptance.environment_failure
            )
            checks["deterministic_repeat"] = bool(res.deterministic)
            if not res.deterministic:
                res.reasons.append("repeated acceptance run produced different outcomes")

        # -- test-quality safeguards --------------------------------------
        trivial = _trivial_test_findings(challenge)
        checks["tests_have_meaningful_assertions"] = not trivial
        if trivial:
            res.reasons.extend(trivial)

        required = [
            "baseline_fails_as_expected", "reference_patch_applies",
            "no_regressions", "no_pre_existing_tests_removed",
            "reference_passes_acceptance", "tests_have_meaningful_assertions",
        ]
        if repeats > 1:
            required.append("deterministic_repeat")
        res.verdict = "VALIDATED" if all(checks.get(k) for k in required) else "REJECTED"
        if res.verdict == "VALIDATED":
            res.reasons.append(
                f"{len(res.failing_on_baseline)} of {len(res.reference_acceptance.outcomes)} "
                f"acceptance tests fail on the baseline and all pass on the reference; "
                f"{res.reference_regression.passed} pre-existing tests still pass"
            )
        res.checks = checks
        return res
    finally:
        res.duration_s = round(time.time() - started, 3)
        if owns_workdir and not keep_workspace:
            shutil.rmtree(workdir, ignore_errors=True)


def _trivial_test_findings(challenge: Challenge) -> List[str]:
    """Static safeguards against tests that cannot distinguish an implementation."""
    src = challenge.tests.source
    findings: List[str] = []
    bodies = re.split(r"(?:^|\n)def test_", src)[1:]
    if not bodies:
        return ["generated test module contains no test functions"]
    no_assert = [
        b.split("(")[0] for b in bodies
        if "assert" not in b and "pytest.raises" not in b
    ]
    if no_assert:
        findings.append(f"tests without assertions: {', '.join(no_assert[:5])}")
    if re.search(r"\n\s*assert True\s*$", src, re.M):
        findings.append("test module contains a vacuous `assert True`")
    for lib in ("requests.get(", "urllib.request", "socket.create_connection", "httpx.get("):
        if lib in src:
            findings.append(f"tests reach an uncontrolled external service via {lib}")
    if re.search(r"time\.sleep\(\s*[1-9]", src):
        findings.append("tests sleep for a non-trivial duration")
    if "random." in src and "seed" not in src:
        findings.append("tests use unseeded randomness")
    if "datetime.now()" in src or "time.time()" in src:
        findings.append("tests depend on wall-clock time")
    return findings
