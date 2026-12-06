"""Dashboard HTTP API."""
import pytest

pytest.importorskip("fastapi", reason="dashboard dependencies are optional")
# starlette's TestClient needs an HTTP client library; without it these tests are
# skipped rather than failing collection and taking the whole suite down with them.
try:
    from fastapi.testclient import TestClient        # noqa: E402
except RuntimeError as exc:                          # pragma: no cover
    pytest.skip(f"dashboard test client unavailable: {exc}", allow_module_level=True)

from web.server import app                           # noqa: E402

client = TestClient(app)


def test_status_lists_recipes_and_provider_availability():
    body = client.get("/api/status").json()
    assert len(body["recipes"]) >= 6
    assert body["providers"]["deterministic"]["available"] is True
    assert len(body["pipeline_stages"]) == 9


def test_index_and_assets_are_served():
    assert "VeriForge" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200


def test_default_source_is_portable():
    """The UI must not display the operator's home directory."""
    source = client.get("/api/status").json()["default_source"]
    assert not source.startswith("/"), source
    assert "Users" not in source and "home" not in source


def test_ingest_endpoint_returns_analysis():
    source = client.get("/api/status").json()["default_source"]
    body = client.post("/api/ingest", json={"source": source}).json()
    assert body["summary"]["route_count"] == 12
    assert all(r["applicable"] for r in body["applicable_recipes"])


def test_ingest_rejects_a_bad_source():
    assert client.post("/api/ingest", json={"source": "/no/such/repo"}).status_code == 400


def test_runs_and_challenge_detail():
    runs = client.get("/api/runs").json()["runs"]
    if not runs:
        pytest.skip("no stored runs; run `python3 -m veriforge generate` first")
    run_id = runs[0]["run_id"]
    detail = client.get(f"/api/runs/{run_id}").json()
    task = detail["manifest"]["challenges"][0]["task_id"]
    ch = client.get(f"/api/runs/{run_id}/challenges/{task}").json()
    assert ch["spec"]["acceptance_criteria"]
    assert "diff --git" in ch["patch_diff"]
    assert "def test_" in ch["tests_source"]
    assert ch["validation"]["verdict"] == "VALIDATED"
    assert client.get(f"/api/runs/{run_id}/report").text.startswith("# VeriForge")


def test_unknown_run_and_task_are_404():
    assert client.get("/api/runs/run_nope").status_code == 404
    runs = client.get("/api/runs").json()["runs"]
    if runs:
        assert client.get(f"/api/runs/{runs[0]['run_id']}/challenges/NOPE").status_code == 404


def test_evaluate_rejects_a_candidate_path_outside_the_candidate_directory():
    runs = client.get("/api/runs").json()["runs"]
    if not runs:
        pytest.skip("no stored runs")
    run_id = runs[0]["run_id"]
    task = client.get(f"/api/runs/{run_id}").json()["manifest"]["challenges"][0]["task_id"]
    resp = client.post("/api/evaluate", json={
        "run_id": run_id, "task_id": task, "candidate_file": "../../../etc/passwd"})
    assert resp.status_code == 404


def test_evaluate_requires_a_candidate():
    runs = client.get("/api/runs").json()["runs"]
    if not runs:
        pytest.skip("no stored runs")
    run_id = runs[0]["run_id"]
    task = client.get(f"/api/runs/{run_id}").json()["manifest"]["challenges"][0]["task_id"]
    assert client.post("/api/evaluate", json={"run_id": run_id, "task_id": task}).status_code == 400
