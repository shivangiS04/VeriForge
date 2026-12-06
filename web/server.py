"""VeriForge dashboard: a small FastAPI app over the factory's stored artefacts.

Run with:  python3 -m uvicorn web.server:app --port 8000 --reload
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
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

app = FastAPI(title="VeriForge", version=__version__)

_jobs: Dict[str, Dict] = {}
_jobs_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run_dir(run_id: str) -> Path:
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
    job_id = uuid.uuid4().hex[:12]
    with _jobs_lock:
        _jobs[job_id] = {"job_id": job_id, "status": "running", "started_at": _now(),
                         "events": [], "request": req.model_dump()}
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
    d = _run_dir(run_id) / "challenges" / task_id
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
    path = HARBOR_RUNS / run_id
    if not run_id.startswith("harbor_") or "/" in run_id or not (path / "summary.json").exists():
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
    for p in sorted(tdir.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        rel = str(p.relative_to(tdir))
        text = p.read_text(errors="replace")
        files[rel] = {"bytes": p.stat().st_size,
                      "executable": bool(p.stat().st_mode & 0o111),
                      "content": text[:PACKAGE_PREVIEW_LIMIT],
                      "truncated": len(text) > PACKAGE_PREVIEW_LIMIT}
    return {"task_id": task_id, "files": files}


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
