"""Driver for the Harbor v0.25.x CLI, which lives in its own Python 3.12+ virtualenv.

VeriForge never imports ``harbor``. It runs:

* ``harbor --version``                           version gate (must be 0.25.x)
* ``harbor task init``                           canonical package scaffold
* ``harbor lint``                                Harbor's static task checks
* ``<harbor python> -c "Task(path)"``            Harbor's own TaskConfig/TaskPaths loader
* ``harbor run -p <task> -a nop|oracle -k 1 -o <jobs> --no-delete -y``
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import container

REPO_ROOT = Path(__file__).resolve().parents[2]
REQUIRED_SERIES = "0.25."


class HarborError(RuntimeError):
    pass


def harbor_bin() -> str:
    candidates = [os.environ.get("VERIFORGE_HARBOR_BIN"),
                  str(REPO_ROOT / ".venv-harbor" / "bin" / "harbor"),
                  shutil.which("harbor")]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise HarborError("Harbor CLI not found. Create it with `make harbor-setup` "
                      "(python3.12 -m venv .venv-harbor && .venv-harbor/bin/pip install "
                      "'harbor==0.25.*') or set VERIFORGE_HARBOR_BIN.")


def harbor_python() -> str:
    py = Path(harbor_bin()).parent / "python"
    if not py.exists():
        raise HarborError(f"no interpreter next to {harbor_bin()}")
    return str(py)


def _run(args: List[str], timeout: int = 600, cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    env = container.tool_env()
    env.setdefault("NO_COLOR", "1")
    env["COLUMNS"] = "200"
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env,
                          cwd=str(cwd) if cwd else None)


def version() -> Dict:
    proc = _run([harbor_bin(), "--version"], timeout=120)
    installed = proc.stdout.strip().split()[-1] if proc.stdout.strip() else ""
    pip = _run([harbor_python(), "-m", "pip", "show", "harbor"], timeout=120)
    location = next((l.split(":", 1)[1].strip() for l in pip.stdout.splitlines()
                     if l.startswith("Location:")), None)
    py = _run([harbor_python(), "--version"], timeout=60).stdout.strip()
    return {"harbor_version": installed, "ok": installed.startswith(REQUIRED_SERIES),
            "required": REQUIRED_SERIES + "x", "harbor_bin": harbor_bin(),
            "harbor_python": py, "package_location": location}


def require_version() -> Dict:
    info = version()
    if not info["ok"]:
        raise HarborError(f"Harbor {info['harbor_version']!r} installed; {info['required']} "
                          "is required")
    return info


def task_init(tasks_dir: Path, name: str, description: str) -> subprocess.CompletedProcess:
    proc = _run([harbor_bin(), "task", "init", name, "-p", str(tasks_dir),
                 "--description", description, "--verifier-mode", "separate",
                 "--author", "VeriForge task factory"], timeout=300)
    if proc.returncode != 0:
        raise HarborError(f"harbor task init failed: {proc.stderr or proc.stdout}")
    return proc


def lint(task_dirs: List[Path], select_all: bool = False) -> Dict:
    args = [harbor_bin(), "lint", *map(str, task_dirs), "--json"]
    if select_all:
        args += ["--select", "ALL"]
    proc = _run(args, timeout=600)
    try:
        findings = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        findings = None
    return {"command": " ".join(args[1:]), "exit_code": proc.returncode,
            "findings": findings, "raw": (proc.stdout + proc.stderr)[-4000:],
            "selected": "ALL" if select_all else "default"}


_LOAD_SCRIPT = r"""
import json, sys
from pathlib import Path
from harbor.models.task.task import Task
from harbor.models.task.verifier_mode import resolve_task_verifier_mode
out = []
for p in sys.argv[1:]:
    try:
        t = Task(Path(p))
        cfg = t.config
        out.append({"path": p, "ok": True,
                    "name": cfg.task.name if cfg.task else None,
                    "schema_version": cfg.schema_version,
                    "verifier_mode": resolve_task_verifier_mode(cfg).value,
                    "network_mode": cfg.environment.network_mode.value,
                    "metadata_keys": sorted((cfg.metadata or {}).keys()),
                    "instruction_chars": len(t.instruction),
                    "artifacts": [a if isinstance(a, str) else a.model_dump() for a in cfg.artifacts],
                    "agent_user": cfg.agent.user,
                    "has_solution": t.paths.solve_path.exists(),
                    "has_test_script": t.paths.discovered_test_path_for(cfg.environment.os) is not None})
    except Exception as exc:
        out.append({"path": p, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
print(json.dumps(out))
"""


def load_tasks(task_dirs: List[Path]) -> List[Dict]:
    """Load each package with Harbor's own Task/TaskConfig/TaskPaths classes."""
    proc = _run([harbor_python(), "-I", "-c", _LOAD_SCRIPT, *map(str, task_dirs)], timeout=300)
    if proc.returncode != 0:
        raise HarborError(f"Harbor task loader crashed: {proc.stderr[-2000:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def run_agent(task_dir: Path, agent: str, jobs_dir: Path, job_name: str,
              timeout: int = 7200) -> Dict:
    """``harbor run -p <task> -a <agent> -k 1 -o <jobs> --no-delete -y`` and parse results."""
    jobs_dir.mkdir(parents=True, exist_ok=True)
    args = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", "1",
            "-o", str(jobs_dir), "--job-name", job_name, "--no-delete", "-y"]
    started = time.time()
    proc = _run(args, timeout=timeout)
    duration = round(time.time() - started, 2)
    job_dir = jobs_dir / job_name
    (job_dir if job_dir.exists() else jobs_dir).mkdir(parents=True, exist_ok=True)
    (job_dir / "harbor_cli_output.log").write_text(
        "$ " + " ".join(["harbor", *args[1:]]) + "\n\n" + proc.stdout + "\n" + proc.stderr)
    return {"agent": agent, "command": "harbor " + " ".join(args[1:]),
            "exit_code": proc.returncode, "duration_s": duration,
            "job_dir": str(job_dir), **parse_job(job_dir)}


def parse_job(job_dir: Path) -> Dict:
    """Extract rewards and trial outcomes from a Harbor job directory."""
    trials = []
    for result_path in sorted(job_dir.rglob("result.json")):
        if result_path.parent == job_dir:
            continue
        try:
            data = json.loads(result_path.read_text())
        except (OSError, ValueError):
            continue
        if "verifier_result" not in data and "trial_name" not in data:
            continue
        vr = data.get("verifier_result") or {}
        rewards = vr.get("rewards") if isinstance(vr, dict) else None
        trial_dir = result_path.parent
        reward_txt = trial_dir / "verifier" / "reward.txt"
        verifier_results = trial_dir / "verifier" / "results.json"
        detail = {}
        if verifier_results.exists():
            try:
                vres = json.loads(verifier_results.read_text())
                detail = {
                    "fail_to_pass": {k: vres.get("fail_to_pass", {}).get(k)
                                     for k in ("expected", "passed")},
                    "pass_to_pass": {k: vres.get("pass_to_pass", {}).get(k)
                                     for k in ("expected", "passed")},
                    "rule": vres.get("rule"),
                    "git_head": vres.get("git_head"),
                    "graded_source_sha256": vres.get("graded_source_sha256"),
                }
            except (OSError, ValueError):
                pass
        exception = data.get("exception_info")
        trials.append({
            "trial_name": data.get("trial_name") or trial_dir.name,
            "trial_dir": str(trial_dir),
            "rewards": rewards,
            "reward": (rewards or {}).get("reward") if isinstance(rewards, dict) else None,
            "reward_txt": reward_txt.read_text().strip() if reward_txt.exists() else None,
            "exception": (exception or {}).get("exception_type") if isinstance(exception, dict) else exception,
            "exception_message": ((exception or {}).get("exception_message") or "")[:500]
            if isinstance(exception, dict) else None,
            "started_at": data.get("started_at"),
            "finished_at": data.get("finished_at"),
            "verifier": detail,
        })
    job_result = job_dir / "result.json"
    summary = None
    if job_result.exists():
        try:
            summary = json.loads(job_result.read_text())
        except (OSError, ValueError):
            summary = None
    return {"trials": trials, "job_summary": summary}
