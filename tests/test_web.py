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


# ---- Harbor factory views ---------------------------------------------------------
def test_harbor_page_and_assets_are_served():
    assert "Harbor" in client.get("/harbor").text
    assert client.get("/static/harbor.js").status_code == 200


def test_harbor_run_and_task_views_read_committed_evidence():
    runs = client.get("/api/harbor/runs").json()
    assert runs, "a committed Harbor factory run is expected under runs/harbor/"
    run = client.get(f"/api/harbor/runs/{runs[0]['run_id']}").json()
    assert run["summary"]["target"]["base_commit"] == "57d9ac6c2cf793217c7d7b5386281539f17d701c"
    task_id = next(t["task_id"] for t in run["summary"]["tasks"] if t["status"] == "BUILT")
    files = client.get(f"/api/harbor/tasks/{task_id}").json()["files"]
    assert {"task.toml", "instruction.md", "environment/Dockerfile", "solution/solve.sh",
            "tests/test.sh", "tests/fail_to_pass.json", "tests/pass_to_pass.json"} <= set(files)


@pytest.mark.parametrize("path", ["/api/harbor/tasks/..%2F..%2Fveriforge",
                                  "/api/harbor/tasks/not-a-task",
                                  "/api/harbor/runs/..%2Fruns",
                                  "/api/harbor/runs/harbor_does_not_exist"])
def test_harbor_views_refuse_unknown_or_traversing_ids(path):
    assert client.get(path).status_code == 404
