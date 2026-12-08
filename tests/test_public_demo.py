"""Public demo mode: the deployed site must be read-only and leak nothing.

These guard the internet-facing configuration. Generating, evaluating and replaying
execute code, so with VERIFORGE_PUBLIC_DEMO=1 they must be refused, and the evidence
endpoints must only ever read whitelisted files of known tasks.
"""
import json
import re

import pytest

pytest.importorskip("fastapi", reason="dashboard dependencies are optional")
try:
    from fastapi.testclient import TestClient
except RuntimeError as exc:                          # pragma: no cover
    pytest.skip(f"dashboard test client unavailable: {exc}", allow_module_level=True)

from web.server import HARBOR_RUNS, app

client = TestClient(app)


@pytest.fixture()
def public(monkeypatch):
    monkeypatch.setenv("VERIFORGE_PUBLIC_DEMO", "1")


def _harbor_run_and_tasks():
    runs = client.get("/api/harbor/runs").json()
    if not runs:
        pytest.skip("no committed Harbor run")
    rid = runs[0]["run_id"]
    tasks = [t["task_id"] for t in client.get(f"/api/harbor/runs/{rid}").json()["summary"]["tasks"]]
    return rid, tasks


def test_healthz_needs_no_docker_and_reports_mode(public):
    body = client.get("/healthz").json()
    assert body["status"] == "ok" and body["public_demo"] is True


@pytest.mark.parametrize("path,payload", [
    ("/api/generate", {}),
    ("/api/generate", {"source": "https://github.com/example/repo"}),
    ("/api/evaluate", {"run_id": "x", "task_id": "y", "diff_text": "--- a\n+++ b\n"}),
    ("/api/evaluate", {"run_id": "x", "task_id": "y", "use_reference": True}),
    ("/api/replay", {"run_id": "x"}),
])
def test_code_running_endpoints_are_refused(public, path, payload):
    assert client.post(path, json=payload).status_code == 403


@pytest.mark.parametrize("source", ["/etc", "/", "..", "https://github.com/example/repo",
                                    "fixtures/../veriforge"])
def test_ingest_cannot_read_arbitrary_paths(public, source):
    assert client.post("/api/ingest", json={"source": source}).status_code == 403


def test_ingest_of_the_bundled_repository_is_allowed(public):
    assert client.post("/api/ingest", json={"source": "fixtures/shopcart"}).status_code == 200


def test_status_reports_public_mode(public):
    assert client.get("/api/status").json()["public_demo"] is True


def test_evidence_for_every_task_is_viewable(public):
    rid, tasks = _harbor_run_and_tasks()
    assert len(tasks) == 5
    for t in tasks:
        assert client.get(f"/api/harbor/tasks/{t}").status_code == 200
        for agent, want in (("nop", 0.0), ("oracle", 1.0)):
            trial = client.get(f"/api/harbor/runs/{rid}/trials/{t}/{agent}").json()
            assert trial["reward"] == want
            assert trial["executed_on_this_server"] is False
            assert "verifier/reward.txt" in trial["files"]
        records = client.get(f"/api/harbor/runs/{rid}/tasks/{t}/records").json()
        assert records["mutation"] is not None
    assert client.get(f"/api/harbor/runs/{rid}/report").status_code == 200


@pytest.mark.parametrize("suffix", ["..%2F..%2Fsummary/nop", "{task}/..", "{task}/bash",
                                    "not-a-task/nop", "{task}/nop%2F..%2F..%2Fsummary"])
def test_trial_endpoint_rejects_traversal_and_unknown_names(public, suffix):
    rid, tasks = _harbor_run_and_tasks()
    path = f"/api/harbor/runs/{rid}/trials/" + suffix.format(task=tasks[0])
    assert client.get(path).status_code in (404, 405)


@pytest.mark.parametrize("path", ["/api/runs/..", "/api/runs/..%2F..%2Fetc",
                                  "/api/harbor/runs/..", "/api/harbor/tasks/..",
                                  "/docs", "/openapi.json", "/redoc"])
def test_no_traversal_and_no_api_explorer(public, path):
    assert client.get(path).status_code in (404, 405)


def test_security_headers_present():
    r = client.get("/harbor")
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_oversized_and_malformed_bodies_are_rejected(public):
    big = client.post("/api/ingest", content=b"x" * 70_000,
                      headers={"content-type": "application/json"})
    assert big.status_code == 413
    bad = client.post("/api/ingest", content=b"{not json",
                      headers={"content-type": "application/json"})
    assert bad.status_code == 422 and b"not json" not in bad.content


def test_public_responses_carry_no_home_paths_or_secrets(public):
    rid, tasks = _harbor_run_and_tasks()
    pages = ["/healthz", "/api/status", "/api/harbor/runs", f"/api/harbor/runs/{rid}",
             f"/api/harbor/runs/{rid}/report", "/api/runs"]
    pages += [f"/api/harbor/runs/{rid}/trials/{t}/{a}" for t in tasks for a in ("nop", "oracle")]
    pages += [f"/api/harbor/tasks/{t}" for t in tasks]
    blob = "".join(client.get(p).text for p in pages)
    assert not re.search(r"/(Users|home)/[A-Za-z0-9._-]+", blob)
    assert not re.search(r"sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}", blob)
