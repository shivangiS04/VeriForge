"""VeriForge dashboard: a small FastAPI app over the factory's stored artefacts.

Run with:  python3 -m uvicorn web.server:app --port 8000 --reload
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from veriforge import __version__                                      # noqa: E402
from veriforge.evaluate import evaluate_candidate, load_challenge_dir, replay_challenge  # noqa: E402
from veriforge.generate import RUNS_DIR, absolute_source, run_pipeline                  # noqa: E402
from veriforge.ingest import IngestError, ingest                       # noqa: E402
from veriforge.providers import provider_status                        # noqa: E402
from veriforge.recipes import all_recipes                              # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
DEFAULT_SOURCE = "fixtures/shopcart"   # shown in the UI; resolved via absolute_source
CANDIDATE_DIR = ROOT / "demo" / "candidates"

app = FastAPI(title="VeriForge", version=__version__, debug=False,
              docs_url=None, redoc_url=None, openapi_url=None)

MAX_REQUEST_BYTES = 64 * 1024
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    # the dashboard is same-origin vanilla JS with no third-party scripts, fonts or CDNs
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
}


@app.middleware("http")
async def _hardening(request: Request, call_next):
    length = request.headers.get("content-length")
    if length is not None:
        try:
            too_big = int(length) > MAX_REQUEST_BYTES
        except ValueError:
            return JSONResponse({"detail": "invalid Content-Length"}, status_code=400)
        if too_big:
            return JSONResponse({"detail": "request body too large"}, status_code=413)
    elif request.method in ("POST", "PUT", "PATCH") and \
            "chunked" in request.headers.get("transfer-encoding", "").lower():
        return JSONResponse({"detail": "chunked request bodies are not accepted"},
                            status_code=411)
    try:
        response = await call_next(request)
    except Exception:          # never leak a traceback, a path or an environment value
        response = JSONResponse({"detail": "internal error"}, status_code=500)
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    if request.url.scheme == "https" or \
            request.headers.get("x-forwarded-proto", "") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


@app.exception_handler(RequestValidationError)
async def _invalid_request(request: Request, exc: RequestValidationError):
    # report which fields were wrong, not the submitted values
    fields = sorted({".".join(str(x) for x in e.get("loc", ())[1:]) or "body"
                     for e in exc.errors()})
    return JSONResponse({"detail": "invalid request", "fields": fields}, status_code=422)


@app.get("/healthz")
def healthz():
    """Liveness for the hosting platform. Touches no Docker, network or subprocess."""
    harbor_ok = any(HARBOR_RUNS.glob("harbor_*/summary.json")) if HARBOR_RUNS.exists() else False
    return {"status": "ok", "version": __version__, "public_demo": public_demo(),
            "evidence_present": harbor_ok}

_jobs: Dict[str, Dict] = {}
_jobs_lock = threading.Lock()

MAX_JOBS_KEPT = 50

# --------------------------------------------------------------------------- #
# Public demo mode  (VERIFORGE_PUBLIC_DEMO=1)
#
# Generating, evaluating and replaying challenges EXECUTES code - a target repository's
# tests and the patches applied to it. On a developer machine that is the point; on a
# public URL it would hand remote code execution to any visitor. In public demo mode the
# server is strictly read-only: every endpoint that runs code or writes to disk answers
# 403, ingestion only reads the bundled repository, and everything shown comes from the
# committed evidence. Nothing here starts Docker or Harbor.
# --------------------------------------------------------------------------- #
PUBLIC_ALLOWED_SOURCES = ("fixtures/shopcart",)


def public_demo() -> bool:
    return os.environ.get("VERIFORGE_PUBLIC_DEMO", "").strip().lower() in ("1", "true", "yes")


READ_ONLY_MESSAGE = (
    "This public deployment is read-only: it shows the committed, already-executed "
    "evidence. Generating, evaluating and replaying run code, so they are only available "
    "when VeriForge runs locally (see readme.md)."
)


def _forbid_in_public_demo() -> None:
    if public_demo():
        raise HTTPException(403, READ_ONLY_MESSAGE)


def _require_allowed_source(source: str) -> None:
    if public_demo() and source.strip().rstrip("/") not in PUBLIC_ALLOWED_SOURCES:
        raise HTTPException(
            403,
            "This public demo only analyses the bundled repository "
            f"({', '.join(PUBLIC_ALLOWED_SOURCES)}). Run VeriForge locally to point it at "
            "your own repository - generation executes that repository's tests.",
        )


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$")


def _safe_id(value: str, kind: str) -> str:
    if not SAFE_ID.match(value or "") or ".." in value:
        raise HTTPException(404, f"unknown {kind}")
    return value


def _run_dir(run_id: str) -> Path:
    _safe_id(run_id, "run")
    path = RUNS_DIR / run_id
    if not (path / "manifest.json").exists():
        raise HTTPException(404, f"unknown run {run_id!r}")
    return path


# --------------------------------------------------------------------------- #
# metadata
# --------------------------------------------------------------------------- #
@app.get("/api/status")
def status():
    return {
        "veriforge_version": __version__,
        "public_demo": public_demo(),
        "allowed_sources": list(PUBLIC_ALLOWED_SOURCES) if public_demo() else None,
        "providers": provider_status(),
        "default_source": DEFAULT_SOURCE,
        "recipes": [
            {"id": r.recipe_id, "category": r.category, "difficulty": r.difficulty,
             "title": r.title, "scope": r.scope}
            for r in all_recipes()
        ],
        "pipeline_stages": [
            "ingest", "analyze", "generate_tasks", "reference_solutions",
            "acceptance_tests", "validate", "score", "variation", "package",
        ],
        "candidates": sorted(p.name for p in CANDIDATE_DIR.glob("*.diff")) if CANDIDATE_DIR.exists() else [],
    }


class IngestRequest(BaseModel):
    source: str = DEFAULT_SOURCE


@app.post("/api/ingest")
def api_ingest(req: IngestRequest):
    _require_allowed_source(req.source)
    try:
        ctx = ingest(absolute_source(req.source))
    except IngestError as exc:
        raise HTTPException(400, str(exc))
    return {
        "summary": ctx.summary(),
        "modules": [
            {"path": m.path, "loc": m.loc, "symbols": len(m.symbols), "is_test": m.is_test,
             "names": [s.name for s in m.symbols[:8]]}
            for m in ctx.modules
        ],
        "routes": [{"method": r.http_method, "path": r.http_path,
                    "handler": f"{r.path}::{r.name}"} for r in ctx.routes],
        "dependencies": ctx.dependencies,
        "skipped": ctx.skipped,
        "applicable_recipes": [
            {"id": r.recipe_id, "category": r.category, "difficulty": r.difficulty,
             "title": r.title, "applicable": r.bind(ctx) is not None,
             "missing_requirements": r.missing_requirements(ctx)}
            for r in all_recipes()
        ],
    }


# --------------------------------------------------------------------------- #
# generation jobs
# --------------------------------------------------------------------------- #
class GenerateRequest(BaseModel):
    source: str = DEFAULT_SOURCE
    provider: str = "deterministic"
    model: Optional[str] = None
    recipes: Optional[List[str]] = None
    repeats: int = 2
    timeout: int = 180
    run_validation: bool = True


def _worker(job_id: str, req: GenerateRequest) -> None:
    def on_event(event: Dict) -> None:
        with _jobs_lock:
            _jobs[job_id]["events"].append(event)

    try:
        manifest = run_pipeline(
            source=req.source, provider_name=req.provider, model=req.model,
            recipes=req.recipes, repeats=req.repeats, timeout=req.timeout,
            validate=req.run_validation, on_event=on_event,
        )
        with _jobs_lock:
            _jobs[job_id].update(status="done", run_id=manifest["run_id"],
                                 finished_at=_now())
    except Exception as exc:  # surfaced to the UI rather than hidden
        with _jobs_lock:
            _jobs[job_id].update(status="error", error=f"{type(exc).__name__}: {exc}",
                                 finished_at=_now())


@app.post("/api/generate")
def api_generate(req: GenerateRequest):
    _forbid_in_public_demo()
    job_id = uuid.uuid4().hex[:12]
    with _jobs_lock:
        _jobs[job_id] = {"job_id": job_id, "status": "running", "started_at": _now(),
                         "events": [], "request": req.model_dump()}
        finished = [k for k, j in _jobs.items() if j["status"] != "running"]
        for k in finished[:-MAX_JOBS_KEPT] if len(finished) > MAX_JOBS_KEPT else []:
            _jobs.pop(k, None)
    threading.Thread(target=_worker, args=(job_id, req), daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def api_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            raise HTTPException(404, f"unknown job {job_id!r}")
        return json.loads(json.dumps(job, default=str))


# --------------------------------------------------------------------------- #
# runs and challenges
# --------------------------------------------------------------------------- #
@app.get("/api/runs")
def api_runs():
    out = []
    for path in sorted(RUNS_DIR.glob("run_*"), reverse=True):
        mf = path / "manifest.json"
        if not mf.exists():
            continue
        m = json.loads(mf.read_text())
        out.append({
            "run_id": m["run_id"], "created_at": m["created_at"],
            "source": m["source"]["name"], "content_hash": m["source"]["content_hash"],
            "totals": m["totals"], "provider": m["configuration"]["provider"],
            "duration_s": m["duration_s"],
        })
    return {"runs": out}


@app.get("/api/runs/{run_id}")
def api_run(run_id: str):
    d = _run_dir(run_id)
    return {
        "manifest": json.loads((d / "manifest.json").read_text()),
        "variation": json.loads((d / "variation_report.json").read_text()),
        "repo_context": json.loads((d / "repo_context.json").read_text())["summary"],
    }


@app.get("/api/runs/{run_id}/report", response_class=PlainTextResponse)
def api_report(run_id: str):
    return (_run_dir(run_id) / "REPORT.md").read_text()


@app.get("/api/runs/{run_id}/challenges/{task_id}")
def api_challenge(run_id: str, task_id: str):
    d = _run_dir(run_id) / "challenges" / _safe_id(task_id, "task")
    if not d.exists():
        raise HTTPException(404, f"unknown task {task_id!r}")

    def load(rel: str, default=None):
        p = d / rel
        if not p.exists():
            return default
        return json.loads(p.read_text()) if p.suffix == ".json" else p.read_text()

    test_files = sorted((d / "reference" / "tests").glob("*.py"))
    return {
        "task_id": task_id,
        "spec": load("candidate/task.json"),
        "task_markdown": load("candidate/TASK.md"),
        "quality": load("quality.json"),
        "validation": load("validation.json"),
        "provenance": load("provenance.json"),
        "patch_ops": load("reference/patch.json"),
        "patch_diff": load("reference/patch.diff", ""),
        "tests_meta": load("reference/tests_meta.json"),
        "tests_source": test_files[0].read_text() if test_files else "",
    }


# --------------------------------------------------------------------------- #
# evaluation + replay
# --------------------------------------------------------------------------- #
class EvaluateRequest(BaseModel):
    run_id: str
    task_id: str
    candidate_file: Optional[str] = None     # a name from demo/candidates
    use_reference: bool = False              # evaluate the stored reference patch
    diff_text: Optional[str] = None          # pasted unified diff


@app.post("/api/evaluate")
def api_evaluate(req: EvaluateRequest):
    _forbid_in_public_demo()
    d = _run_dir(req.run_id)
    manifest = json.loads((d / "manifest.json").read_text())
    challenge = load_challenge_dir(str(d), req.task_id)

    if req.use_reference:
        diff_path = str(d / "challenges" / req.task_id / "reference" / "patch.diff")
        tmpdir = None
    elif req.candidate_file:
        name = Path(req.candidate_file).name       # never leave the candidates dir
        candidate = CANDIDATE_DIR / name
        if not candidate.exists():
            raise HTTPException(404, f"unknown candidate {name!r}")
        diff_path, tmpdir = str(candidate), None
    elif req.diff_text:
        tmpdir = tempfile.mkdtemp(prefix="vf-diff-")
        diff_path = str(Path(tmpdir) / "candidate.diff")
        Path(diff_path).write_text(req.diff_text)
    else:
        raise HTTPException(400, "supply use_reference, candidate_file or diff_text")

    try:
        result = evaluate_candidate(
            repo_root=absolute_source(manifest["source"]["resolved_root"]),
            challenge=challenge, diff_path=diff_path, timeout=180,
        )
    except Exception as exc:
        raise HTTPException(400, f"{type(exc).__name__}: {exc}")
    finally:
        if tmpdir:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)
    result["candidate"] = ("reference patch" if req.use_reference
                           else req.candidate_file or "pasted diff")
    return result


class ReplayRequest(BaseModel):
    run_id: str
    task_id: Optional[str] = None


@app.post("/api/replay")
def api_replay(req: ReplayRequest):
    _forbid_in_public_demo()
    return _replay(req)


def _replay(req: ReplayRequest):
    d = _run_dir(req.run_id)
    manifest = json.loads((d / "manifest.json").read_text())
    ids = [req.task_id] if req.task_id else [c["task_id"] for c in manifest["challenges"]]
    replays = [
        replay_challenge(absolute_source(manifest["source"]["resolved_root"]),
                         load_challenge_dir(str(d), tid), timeout=180)
        for tid in ids
    ]
    (d / "replay_report.json").write_text(json.dumps({"replays": replays}, indent=2))
    return {"replays": replays,
            "all_reproduced": all(r["evidence_reproduced"] for r in replays)}


# --------------------------------------------------------------------------- #
# Harbor factory (read-only views of committed evidence and packages)
# --------------------------------------------------------------------------- #
REPO_ROOT = Path(__file__).resolve().parent.parent
HARBOR_RUNS = REPO_ROOT / "runs" / "harbor"
DATASET = REPO_ROOT / "datasets" / "veriforge"
HARBOR_RUN_FILES = ("summary", "baseline", "baseline_suite", "toolchain", "screening",
                    "harbor_static", "harbor_runs", "variation", "replay", "replay_harbor")
PACKAGE_PREVIEW_LIMIT = 60_000


def _harbor_run(run_id: str) -> Path:
    _safe_id(run_id, "harbor run")
    path = HARBOR_RUNS / run_id
    if not run_id.startswith("harbor_") or not (path / "summary.json").exists():
        raise HTTPException(404, f"unknown harbor run {run_id}")
    return path


def _task_dir(task_id: str) -> Path:
    known = {p.name: p for p in DATASET.iterdir() if (p / "task.toml").exists()} \
        if DATASET.exists() else {}
    if task_id not in known:
        raise HTTPException(404, f"unknown task {task_id}")
    return known[task_id]


@app.get("/api/harbor/runs")
def api_harbor_runs():
    rows = []
    for p in sorted(HARBOR_RUNS.glob("harbor_*"), reverse=True):
        if (p / "summary.json").exists():
            s = json.loads((p / "summary.json").read_text())
            rows.append({"run_id": s["run_id"], "created_at": s["created_at"],
                         "totals": s["totals"]})
    return rows


@app.get("/api/harbor/runs/{run_id}")
def api_harbor_run(run_id: str):
    path = _harbor_run(run_id)
    out = {}
    for name in HARBOR_RUN_FILES:
        f = path / f"{name}.json"
        out[name] = json.loads(f.read_text()) if f.exists() else None
    return out


@app.get("/api/harbor/runs/{run_id}/report", response_class=PlainTextResponse)
def api_harbor_report(run_id: str):
    return (_harbor_run(run_id) / "REPORT.md").read_text()


@app.get("/api/harbor/tasks/{task_id}")
def api_harbor_task(task_id: str):
    tdir = _task_dir(task_id)
    files = {}
    root = tdir.resolve()
    for p in sorted(tdir.rglob("*")):
        if p.is_symlink() or not p.is_file() or "__pycache__" in p.parts:
            continue
        if root not in p.resolve().parents:
            continue
        rel = str(p.relative_to(tdir))
        text = p.read_text(errors="replace")
        files[rel] = {"bytes": p.stat().st_size,
                      "executable": bool(p.stat().st_mode & 0o111),
                      "content": text[:PACKAGE_PREVIEW_LIMIT],
                      "truncated": len(text) > PACKAGE_PREVIEW_LIMIT}
    return {"task_id": task_id, "files": files}


# Whitelisted, read-only views of one Harbor trial and of the per-task validation records.
# Nothing is addressed by caller-supplied path: the task must be in the run's summary, the
# agent must be one of the three that were run, and only the files listed here are read.
HARBOR_AGENTS = ("nop", "oracle", "isolation-probe")
TRIAL_FILES = ("result.json", "trial.log", "verifier/reward.txt", "verifier/test-stdout.txt",
               "verifier/fail_to_pass.log", "verifier/pass_to_pass.log",
               "agent/oracle.txt", "agent/isolation_probe.json")
JOB_FILES = ("result.json", "job.log")
TASK_RECORDS = ("mutation", "local_validation", "manifest_selection")
EVIDENCE_PREVIEW_LIMIT = 40_000


def _known_task(run_path: Path, task_id: str) -> str:
    _safe_id(task_id, "task")
    summary = json.loads((run_path / "summary.json").read_text())
    if task_id not in {t["task_id"] for t in summary.get("tasks", [])}:
        raise HTTPException(404, "unknown task")
    return task_id


def _read_preview(path: Path) -> Dict:
    text = path.read_text(errors="replace")
    return {"bytes": path.stat().st_size, "content": text[:EVIDENCE_PREVIEW_LIMIT],
            "truncated": len(text) > EVIDENCE_PREVIEW_LIMIT}


@app.get("/api/harbor/runs/{run_id}/trials/{task_id}/{agent}")
def api_harbor_trial(run_id: str, task_id: str, agent: str):
    run_path = _harbor_run(run_id)
    _known_task(run_path, task_id)
    if agent not in HARBOR_AGENTS:
        raise HTTPException(404, "unknown agent")
    record = (json.loads((run_path / "harbor_runs.json").read_text())
              .get(task_id, {}).get(agent))
    job = run_path / "harbor-jobs" / f"{task_id}-{agent}"
    if not record or not job.is_dir():
        raise HTTPException(404, "no Harbor trial recorded for this task and agent")
    files = {}
    for name in JOB_FILES:
        if (job / name).is_file():
            files[f"job/{name}"] = _read_preview(job / name)
    trials = sorted(p for p in job.iterdir() if p.is_dir() and not p.is_symlink())
    if trials:
        for name in TRIAL_FILES:
            f = trials[0] / name
            if f.is_file() and not f.is_symlink():
                files[name] = _read_preview(f)
    return {
        "task_id": task_id, "agent": agent,
        "reward": record.get("reward"), "exit_code": record.get("exit_code"),
        "duration_s": record.get("duration_s"), "exception": record.get("exception"),
        "command": record.get("command"), "trial_name": record.get("trial_name"),
        "recorded": True, "executed_on_this_server": False,
        "files": files,
    }


@app.get("/api/harbor/runs/{run_id}/tasks/{task_id}/records")
def api_harbor_task_records(run_id: str, task_id: str):
    run_path = _harbor_run(run_id)
    _known_task(run_path, task_id)
    out = {}
    for name in TASK_RECORDS:
        f = run_path / "tasks" / task_id / f"{name}.json"
        out[name] = json.loads(f.read_text()) if f.is_file() and not f.is_symlink() else None
    return out


@app.get("/harbor")
def harbor_page():
    return FileResponse(STATIC / "harbor.html")


# --------------------------------------------------------------------------- #
# static
# --------------------------------------------------------------------------- #
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
