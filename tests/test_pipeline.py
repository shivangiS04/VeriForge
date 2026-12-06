"""End-to-end pipeline, packaging, replay and candidate evaluation."""
import json
from pathlib import Path

import pytest

from veriforge.cli import main
from veriforge.evaluate import evaluate_candidate, load_challenge_dir, replay_challenge
from veriforge.generate import run_pipeline

RECIPES = ["inventory_oversell", "digital_shipping"]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("vfrun")
    source = str(Path(__file__).resolve().parent.parent / "fixtures" / "shopcart")
    manifest = run_pipeline(source=source, out_dir=str(out), recipes=RECIPES, repeats=2)
    return manifest, out


def test_pipeline_validates_every_generated_task(run):
    manifest, _ = run
    assert manifest["totals"]["tasks_generated"] == len(RECIPES)
    assert manifest["totals"]["tasks_validated"] == len(RECIPES)
    assert manifest["totals"]["baseline_failures_confirmed"] > 0
    assert manifest["totals"]["regression_tests_rerun"] > 0


def test_manifest_records_full_provenance(run):
    manifest, _ = run
    src, cfg, env = manifest["source"], manifest["configuration"], manifest["environment"]
    assert len(src["content_hash"]) == 64
    assert cfg["provider"]["live_model_calls"] is False
    assert env["prompt_template_version"] and env["python"] and env["pytest"]
    assert cfg["repeats"] == 2


def test_stored_artifacts_carry_no_machine_specific_paths(run):
    """Committed evidence is part of the submission; it must not leak a home directory."""
    import re
    manifest, out = run
    assert manifest["source"]["resolved_root"] == "fixtures/shopcart"
    blob = ""
    for path in out.rglob("*"):
        if path.is_file() and path.suffix in (".json", ".md", ".diff", ".py"):
            blob += path.read_text(errors="replace")
    leaked = sorted(set(re.findall(r"/(?:Users|home)/[A-Za-z0-9._-]+", blob)))
    assert leaked == [], f"machine-specific paths in stored artefacts: {leaked}"


def test_replay_works_from_the_portable_stored_path(run):
    """A relative stored source path must still resolve for replay."""
    from veriforge.generate import absolute_source
    manifest, out = run
    repo = absolute_source(manifest["source"]["resolved_root"])
    assert Path(repo).is_absolute() and Path(repo).exists()
    res = replay_challenge(repo, load_challenge_dir(str(out), manifest["challenges"][0]["task_id"]))
    assert res["evidence_reproduced"] is True


def test_artifacts_are_written_for_every_task(run):
    manifest, out = run
    for c in manifest["challenges"]:
        d = out / "challenges" / c["task_id"]
        for rel in ("candidate/task.json", "candidate/TASK.md", "reference/patch.json",
                    "reference/patch.diff", "reference/tests_meta.json",
                    "validation.json", "quality.json", "provenance.json"):
            assert (d / rel).exists(), rel
        assert list((d / "reference" / "tests").glob("*.py"))


def test_candidate_bundle_holds_no_reference_material(run):
    manifest, out = run
    for c in manifest["challenges"]:
        cand = out / "challenges" / c["task_id"] / "candidate"
        names = {p.name for p in cand.rglob("*")}
        assert names == {"task.json", "TASK.md"}
        blob = (cand / "TASK.md").read_text() + (cand / "task.json").read_text()
        assert "diff --git" not in blob
        assert "def test_" not in blob


def test_every_challenge_package_pins_the_starting_repository_version(run):
    """A challenge is only reproducible if it says which repository version it targets."""
    import json
    manifest, out = run
    for c in manifest["challenges"]:
        d = out / "challenges" / c["task_id"]
        spec = json.loads((d / "candidate" / "task.json").read_text())
        prov = json.loads((d / "provenance.json").read_text())
        assert len(spec["source_content_hash"]) == 64
        assert spec["source_content_hash"] == prov["repo_content_hash"]
        assert spec["source_git_commit"] == prov["repo_git_commit"]
        assert spec["source_content_hash"] in (d / "candidate" / "TASK.md").read_text()


def test_run_level_reports_exist(run):
    _, out = run
    assert (out / "REPORT.md").exists()
    report = (out / "REPORT.md").read_text()
    assert "Per-task evidence" in report and "Known limitations" in report
    validation = json.loads((out / "validation_report.json").read_text())
    assert set(validation["per_task"]) == {c for c in validation["per_task"]}
    assert json.loads((out / "variation_report.json").read_text())["pair_count"] == 1


def test_stored_evidence_replays(run):
    manifest, out = run
    repo = manifest["source"]["resolved_root"]
    for c in manifest["challenges"]:
        res = replay_challenge(repo, load_challenge_dir(str(out), c["task_id"]))
        assert res["content_hash_matches"] is True
        assert res["patch_applies"] is True
        assert res["evidence_reproduced"] is True
        assert res["baseline_failures"] == c["baseline_failures"]


def test_reference_patch_passes_the_evaluation_runner(run):
    manifest, out = run
    c = manifest["challenges"][0]
    diff = out / "challenges" / c["task_id"] / "reference" / "patch.diff"
    result = evaluate_candidate(
        repo_root=manifest["source"]["resolved_root"],
        challenge=load_challenge_dir(str(out), c["task_id"]),
        diff_path=str(diff),
    )
    assert result["overall"] == "PASS"
    assert result["acceptance"]["failed"] == 0
    assert result["regression"]["status"] == "ok"


def test_a_partial_candidate_is_failed_by_the_hidden_suite(run):
    manifest, out = run
    root = Path(__file__).resolve().parent.parent
    candidate = root / "demo" / "candidates" / "digital_shipping_naive.diff"
    task = next(c["task_id"] for c in manifest["challenges"]
                if "digital" in c["task_id"].lower())
    result = evaluate_candidate(
        repo_root=manifest["source"]["resolved_root"],
        challenge=load_challenge_dir(str(out), task),
        diff_path=str(candidate),
    )
    assert result["overall"] == "FAIL"
    assert result["acceptance"]["failed"] > 0
    assert result["regression"]["status"] == "ok"   # it regresses nothing; it is just incomplete
    assert result["diagnostics"]["failing_tests"]


def test_evaluate_requires_exactly_one_solution_source(run):
    from veriforge.evaluate import EvaluationError
    manifest, out = run
    ch = load_challenge_dir(str(out), manifest["challenges"][0]["task_id"])
    with pytest.raises(EvaluationError):
        evaluate_candidate(manifest["source"]["resolved_root"], ch)


# --- CLI smoke ---------------------------------------------------------------
@pytest.mark.parametrize("argv", [["recipes"], ["providers"], ["ingest"]])
def test_cli_commands_exit_cleanly(argv, capsys):
    assert main(argv) == 0
    assert capsys.readouterr().out.strip()
