"""Offline tests for the Harbor task factory (no Docker, no network, no Harbor install).

Container execution, `harbor lint` and `harbor run` are exercised by the factory run
itself; its evidence is committed under runs/harbor/. These tests pin the logic that
decides what goes into a package and how a reward is computed.
"""
import ast
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from veriforge.harbor_factory import templates
from veriforge.harbor_factory.baseline import BaselineError, TargetConfig
from veriforge.harbor_factory.catalog import CATALOG, CapabilityEntry, Proposal
from veriforge.harbor_factory.features import all_feature_recipes
from veriforge.harbor_factory.features.dynamic import DynamicRecipe, SynthesisError
from veriforge.harbor_factory.harbor_cli import parse_job
from veriforge.harbor_factory.localval import changed_symbols, git_diff
from veriforge.harbor_factory.repo_map import ClassInfo, RepoMap
from veriforge.harbor_factory.screening import behavioural_similarity, screen

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "veriforge" / "harbor_factory" / "assets"
SHA = "57d9ac6c2cf793217c7d7b5386281539f17d701c"


@pytest.fixture(scope="module")
def cfg():
    return TargetConfig.load("click")


# --------------------------------------------------------------------------- #
# target configuration and templates
# --------------------------------------------------------------------------- #
def test_target_config_pins_the_approved_baseline(cfg):
    assert cfg.repository == "pallets/click"
    assert cfg.base_commit == SHA
    assert cfg.repository_version == "8.5.1"
    assert cfg.license == "BSD-3-Clause"
    assert "@sha256:" in cfg.runtime["python_image"]


def test_short_or_guessed_sha_is_rejected(tmp_path):
    data = json.loads((ROOT / "configs" / "targets" / "click.json").read_text())
    data["base_commit"] = "57d9ac6"
    path = tmp_path / "t.json"
    path.write_text(json.dumps(data))
    with pytest.raises(BaselineError):
        TargetConfig.load(str(path))


def test_factory_refuses_a_non_approved_commit():
    from veriforge.harbor_factory.factory import run_factory
    with pytest.raises(BaselineError, match="not the approved baseline"):
        run_factory(base_commit="0" * 40)


def test_dockerfile_checks_out_exact_commit_and_leaks_nothing(cfg):
    df = templates.dockerfile(cfg)
    assert f"ARG BASE_COMMIT={SHA}" in df
    assert 'test "$(git -C /app rev-parse HEAD)" = "${BASE_COMMIT}"' in df
    assert "--depth 1 origin" in df and "remote remove origin" in df
    assert "COPY" not in df and "ADD " not in df          # no solution/tests in the image
    for pkg in cfg.runtime["python_packages"]:
        assert "==" in pkg and pkg in df                  # pinned dependencies
    assert "useradd" in df                                # non-root agent user


def test_solve_script_fails_closed(cfg):
    sh = templates.solve_sh(cfg)
    assert sh.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in sh
    assert "git apply --check" in sh
    assert f'BASE_COMMIT="{SHA}"' in sh


@pytest.mark.parametrize("recipe", all_feature_recipes(), ids=lambda r: r.recipe_id)
def test_task_toml_uses_harbor_schema_fields_only(cfg, recipe):
    text = templates.task_toml(schema_version="1.4", task_name=f"veriforge/x-{recipe.slug}",
                               recipe=recipe, cfg=cfg,
                               metadata={"base_commit": SHA, "repository": cfg.repository,
                                         "selection_score": 0.9})
    data = tomllib.loads(text)
    assert set(data) == {"schema_version", "artifacts", "task", "metadata", "verifier",
                         "agent", "environment"}
    assert set(data["task"]) == {"name", "version", "description", "authors", "keywords"}
    assert "base_commit" not in data["task"]
    assert data["metadata"]["base_commit"] == SHA
    assert data["verifier"]["environment_mode"] == "separate"
    assert data["environment"]["network_mode"] == "no-network"
    assert data["agent"]["user"] == "agent"
    assert data["artifacts"] == [{"source": "/app/src", "exclude": ["__pycache__", "*.pyc"]}]


# --------------------------------------------------------------------------- #
# feature recipes
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("recipe", all_feature_recipes(), ids=lambda r: r.recipe_id)
def test_recipe_is_complete_and_does_not_leak(cfg, recipe):
    ops = recipe.patch()
    assert ops and all(op.op == "replace_once" and op.old and op.path.startswith("src/click/")
                       for op in ops)
    tree = ast.parse(recipe.test_source())
    tests = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
             and n.name.startswith("test_")]
    assert len(tests) >= 8
    assert len(recipe.mutants()) >= 3
    spec = recipe.instruction()
    assert len(spec.requirements) >= 5 and len(spec.acceptance_criteria) >= 5
    instruction = templates.instruction_md(recipe, cfg)
    for name in tests:
        assert name not in instruction, f"hidden test name {name} leaks into instruction.md"
    for hidden in ("reference.patch", "fail_to_pass", "pass_to_pass", "grade.py"):
        assert hidden not in instruction
    assert SHA in instruction
    assert not any(word in recipe.title.lower() for word in ("fix", "bug", "repair"))


def test_recipes_are_distinct_features():
    recipes = all_feature_recipes()
    assert len({r.category for r in recipes}) == len(recipes)
    assert len({tuple(r.new_api) for r in recipes}) == len(recipes)


# --------------------------------------------------------------------------- #
# screening
# --------------------------------------------------------------------------- #
def _repo(tmp_path):
    repo = RepoMap(root=str(tmp_path), package="click", package_dir="src/click")
    repo.modules = {"core": {"path": "src/click/core.py"}, "types": {"path": "src/click/types.py"},
                    "__init__": {"path": "src/click/__init__.py"}}
    repo.classes = {
        "core.Group": ClassInfo("Group", "core", 1, ["Command"],
                                ["get_command", "add_command", "resolve_command",
                                 "format_commands", "list_commands", "invoke", "__init__"],
                                ["name"], ["commands", "chain"]),
        "core.Command": ClassInfo("Command", "core", 1, [],
                                  ["__init__", "parse_args", "make_context", "format_help",
                                   "format_epilog", "get_params"],
                                  ["name", "hidden", "deprecated"], ["hidden"]),
    }
    repo.public_api = {"Group": "core", "Command": "core"}
    return repo


def _proposal(entry, pid):
    return Proposal(pid, "test", entry, list(entry.integration_points), [])


def test_screening_gates_with_evidence(tmp_path):
    repo = _repo(tmp_path)
    feature = CapabilityEntry("aliases", "Command aliases", "feature", "groups", "resolution",
                              "Commands get alternative names.", "m", "o",
                              ["click.core.Group.get_command"], ["aliases"],
                              interaction_kinds=["cli-invoke"], recipe_id="x")
    dup = CapabilityEntry("prefix", "Prefix matching", "feature", "groups", "resolution",
                          "Commands resolve by prefix.", "m", "o",
                          ["click.core.Group.get_command"], ["allow_abbrev"],
                          interaction_kinds=["cli-invoke"], recipe_id="y")
    exists = CapabilityEntry("hidden", "Hidden commands", "feature", "help", "help",
                             "Hide commands.", "m", "o", ["click.core.Command.__init__"],
                             ["hidden"])
    bugfix = CapabilityEntry("fixit", "Fix broken help wrapping", "feature", "help", "help",
                             "Repair the incorrect wrapping.", "m", "o",
                             ["click.core.Command.format_help"], ["wrap_fix"])
    ungrounded = CapabilityEntry("ghost", "Ghost", "feature", "x", "x", "c", "m", "o",
                                 ["click.core.Nope.method"], ["ghost"])
    proposals = [_proposal(e, f"P{i}") for i, e in
                 enumerate([feature, dup, exists, bugfix, ungrounded], 1)]
    ungrounded_p = proposals[-1]
    ungrounded_p.grounded_points, ungrounded_p.missing_points = [], ["click.core.Nope.method"]
    result = screen(proposals, repo, count=1, upstream_identifiers={"allow_abbrev"},
                    upstream_ref="main",
                    implementation_check=lambda p: {"binds": True, "lines_added": 50,
                                                    "tests": 10, "mutants": 4})
    stages = {d.capability_id: (d.status, d.stage) for d in result["decisions"]}
    assert stages["aliases"] == ("selected", "selected")
    assert stages["prefix"] == ("rejected", "novelty")        # found upstream
    assert stages["hidden"] == ("rejected", "novelty")        # found at baseline
    assert stages["fixit"] == ("rejected", "scope")           # bug-fix language
    assert stages["ghost"] == ("rejected", "grounding")
    assert result["complete"]


def test_near_duplicates_and_unimplementable_proposals_are_rejected(tmp_path):
    repo = _repo(tmp_path)
    a = CapabilityEntry("a", "A", "feature", "groups", "resolution", "alpha", "m", "o",
                        ["click.core.Group.get_command", "click.core.Group.resolve_command"],
                        ["aa"], interaction_kinds=["cli-invoke"], recipe_id="ra")
    b = CapabilityEntry("b", "B", "feature", "groups", "resolution", "beta", "m", "o",
                        ["click.core.Group.get_command", "click.core.Group.resolve_command"],
                        ["bb"], interaction_kinds=["cli-invoke"], recipe_id="rb")
    c = CapabilityEntry("c", "C", "feature", "help", "help-page", "gamma", "m", "o",
                        ["click.core.Command.format_help"], ["cc"],
                        interaction_kinds=["help-output"])
    props = [_proposal(e, f"P{i}") for i, e in enumerate([a, b, c], 1)]
    assert behavioural_similarity(props[0], props[1])["combined"] >= 0.5

    def impl(p):
        return ({"binds": True, "lines_added": 60, "tests": 12, "mutants": 4}
                if p.entry.recipe_id else {"binds": False, "reason": "no strategy"})

    result = screen(props, repo, count=2, upstream_identifiers=set(), upstream_ref="main",
                    implementation_check=impl)
    stages = {d.capability_id: d.stage for d in result["decisions"]}
    assert stages["a"] == "selected"
    assert stages["b"] == "duplicate"
    assert stages["c"] == "implementability"
    assert not result["complete"]                 # never pads the dataset


def test_catalog_links_exactly_the_available_recipes():
    linked = {e.recipe_id for e in CATALOG if e.recipe_id}
    assert linked == {r.recipe_id for r in all_feature_recipes()}


# --------------------------------------------------------------------------- #
# verifier: vf_report plugin and grade.py reward rules
# --------------------------------------------------------------------------- #
def _fake_repo(tmp_path, feature_impl=True, regress=False, broken_import=False):
    """A miniature repository whose package is called ``click``, because the packaged
    grade.py checks ``import click, click.testing`` before running any test."""
    repo = tmp_path / "app"
    (repo / "src" / "click").mkdir(parents=True)
    (repo / "tests").mkdir()
    body = "def double(x):\n    return x * 2\n"
    if feature_impl == "partial":
        body += "def triple(x):\n    return x * 3 if x < 10 else 0\n"
    elif feature_impl:
        body += "def triple(x):\n    return x * 3\n"
    if regress:
        body = body.replace("x * 2", "x * 2 + 1")
    if broken_import:
        body += "raise ImportError('broken')\n"
    (repo / "src" / "click" / "__init__.py").write_text(body)
    (repo / "src" / "click" / "testing.py").write_text("")
    (repo / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\ntestpaths = ['tests']\npythonpath = ['src']\n")
    (repo / "tests" / "test_existing.py").write_text(
        "import click\n\ndef test_double():\n    assert click.double(2) == 4\n\n"
        "def test_double_zero():\n    assert click.double(0) == 0\n")
    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("grade.py", "vf_report.py"):
        (tests / name).write_text((ASSETS / name).read_text())
    (tests / "test_feature.py").write_text(
        "import click\n\ndef test_small():\n    assert click.triple(2) == 6\n\n"
        "def test_large():\n    assert click.triple(20) == 60\n")
    (tests / "fail_to_pass.json").write_text(json.dumps(
        ["tests/test_feature.py::test_large", "tests/test_feature.py::test_small"]))
    (tests / "pass_to_pass.json").write_text(json.dumps(
        ["tests/test_existing.py::test_double", "tests/test_existing.py::test_double_zero"]))
    return repo, tests


def _grade(tmp_path, repo, tests):
    logs = tmp_path / "logs"
    env = dict(os.environ, VF_TESTS_DIR=str(tests), VF_REPO_DIR=str(repo), VF_LOGS_DIR=str(logs),
               PYTHONPATH=str(repo / "src"))
    proc = subprocess.run([sys.executable, str(tests / "grade.py")], env=env,
                          capture_output=True, text=True, timeout=300)
    reward = logs / "reward.txt"
    return proc.returncode, (float(reward.read_text()) if reward.exists() else None), logs


@pytest.mark.parametrize(("kwargs", "expected"), [
    ({"feature_impl": True}, 1.0),
    ({"feature_impl": False}, 0.0),
    ({"feature_impl": "partial"}, 0.5),
    ({"feature_impl": True, "regress": True}, 0.0),
    ({"feature_impl": True, "broken_import": True}, 0.0),
])
def test_grade_reward_rules(tmp_path, kwargs, expected):
    repo, tests = _fake_repo(tmp_path, **kwargs)
    code, reward, logs = _grade(tmp_path, repo, tests)
    assert code == 0
    assert reward == expected
    results = json.loads((logs / "results.json").read_text())
    assert results["reward"] == expected


def test_grade_environment_failure_writes_no_reward(tmp_path):
    repo, tests = _fake_repo(tmp_path)
    (tests / "pass_to_pass.json").write_text("{not json")
    code, reward, logs = _grade(tmp_path, repo, tests)
    assert code == 3
    assert reward is None
    assert (logs / "environment_failure.txt").exists()


def test_vf_report_records_every_outcome(tmp_path):
    (tmp_path / "test_x.py").write_text(
        "import pytest\n"
        "def test_ok(): pass\n"
        "def test_bad(): assert False\n"
        "@pytest.fixture\ndef boom():\n    raise RuntimeError\n"
        "def test_err(boom): pass\n"
        "@pytest.mark.skip\ndef test_skip(): pass\n"
        "@pytest.mark.xfail\ndef test_xf(): assert False\n")
    report = tmp_path / "r.json"
    subprocess.run([sys.executable, "-m", "pytest", "-p", "vf_report", "-p", "no:cacheprovider",
                    "-q", "test_x.py"], cwd=tmp_path, capture_output=True, timeout=120,
                   env=dict(os.environ, PYTHONPATH=str(ASSETS), VF_REPORT_PATH=str(report)))
    tests = json.loads(report.read_text())["tests"]
    assert tests == {"test_x.py::test_ok": "passed", "test_x.py::test_bad": "failed",
                     "test_x.py::test_err": "error", "test_x.py::test_skip": "skipped",
                     "test_x.py::test_xf": "xfailed"}


# --------------------------------------------------------------------------- #
# patch rendering, symbol diff, Harbor job parsing
# --------------------------------------------------------------------------- #
def test_git_diff_and_changed_symbols(tmp_path):
    for name, body in (("base", "class A:\n    def f(self):\n        return 1\n"),
                       ("ref", "class A:\n    def f(self):\n        return 2\n\n"
                               "    def g(self):\n        return 3\n")):
        (tmp_path / name / "pkg").mkdir(parents=True)
        (tmp_path / name / "pkg" / "m.py").write_text(body)
    diff = git_diff(tmp_path, "base", "ref", ["pkg/m.py"])
    assert "--- a/pkg/m.py" in diff and "+++ b/pkg/m.py" in diff
    delta = changed_symbols(tmp_path / "base", tmp_path / "ref", ["pkg/m.py"])["pkg/m.py"]
    assert delta == {"added": ["A.g"], "modified": ["A", "A.f"]}


def test_parse_job_reads_harbor_trial_results(tmp_path):
    trial = tmp_path / "task__abc"
    (trial / "verifier").mkdir(parents=True)
    (trial / "result.json").write_text(json.dumps({
        "trial_name": "task__abc", "verifier_result": {"rewards": {"reward": 1.0}},
        "exception_info": None}))
    (trial / "verifier" / "reward.txt").write_text("1.0\n")
    (trial / "verifier" / "results.json").write_text(json.dumps({
        "fail_to_pass": {"expected": 3, "passed": 3}, "pass_to_pass": {"expected": 9, "passed": 9},
        "rule": "all", "git_head": SHA}))
    (tmp_path / "result.json").write_text(json.dumps({"n_trials": 1}))
    parsed = parse_job(tmp_path)
    assert parsed["trials"][0]["reward"] == 1.0
    assert parsed["trials"][0]["reward_txt"] == "1.0"
    assert parsed["trials"][0]["verifier"]["fail_to_pass"] == {"expected": 3, "passed": 3}


# --------------------------------------------------------------------------- #
# LLM path: structured proposals and synthesized recipes (no live calls here)
# --------------------------------------------------------------------------- #
def _synthesis_reply():
    return {
        "slug": "demo-feature", "title": "Demo", "summary": "s", "category": "c",
        "edits": [{"path": "src/click/core.py", "old": "a", "new": "b"}],
        "test_source": "def test_x():\n    assert False\n",
        "instruction": {"objective": "o", "context": "c", "current_behaviour": "b",
                        "requirements": ["r"], "expected_behaviour": "e",
                        "acceptance_criteria": ["a"]},
        "mutants": [{"mutant_id": "m1", "edits": [{"path": "src/click/core.py", "old": "b",
                                                   "new": "c"}]}],
    }


def test_dynamic_recipe_from_model_reply():
    r = DynamicRecipe(_synthesis_reply(), recipe_id="llm_demo", package_dir="src/click",
                      source="llm:test")
    assert r.patch()[0].path == "src/click/core.py"
    assert r.mutants()[0].mutant_id == "m1"


@pytest.mark.parametrize("mutate", [
    lambda d: d["edits"][0].update(path="tests/test_core.py"),   # outside the package
    lambda d: d["edits"][0].update(path="src/click/../../x.py"),
    lambda d: d.update(test_source="def broken(:"),
    lambda d: d.update(slug="Bad Slug"),
    lambda d: d.pop("instruction"),
])
def test_dynamic_recipe_rejects_malformed_replies(mutate):
    data = _synthesis_reply()
    mutate(data)
    with pytest.raises(SynthesisError):
        DynamicRecipe(data, recipe_id="llm_demo", package_dir="src/click", source="llm:test")


def test_propose_features_parses_structured_json(monkeypatch):
    from veriforge.providers.base import AnthropicProvider
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    provider = AnthropicProvider(model="claude-opus-5-5")
    reply = json.dumps([{"capability_id": "aliases", "title": "Aliases",
                         "capability": "c", "integration_points": ["click.core.Group"],
                         "probes": ["aliases"], "interaction_kinds": ["cli-invoke"]},
                        {"title": "missing capability_id is skipped"}])
    monkeypatch.setattr(provider, "_call", lambda *a, **k: "Here you go:\n" + reply)
    proposals, info = provider.propose_features({}, "pallets/click")
    assert [p.entry.capability_id for p in proposals] == ["llm_aliases"]
    assert proposals[0].source == "llm:claude-opus-5-5"
    assert info["live_model_calls"] is True and info["proposals_returned"] == 1


def test_propose_features_failure_is_reported_not_faked(monkeypatch):
    from veriforge.providers.base import AnthropicProvider
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    provider = AnthropicProvider()

    def boom(*a, **k):
        raise OSError("network disabled in tests")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    proposals, info = provider.propose_features({}, "pallets/click")
    assert proposals == []
    assert info["live_model_calls"] is False and "OSError" in info["error"]


def test_grade_refuses_a_log_directory_that_overlaps_the_graded_tree(tmp_path, cfg):
    from veriforge.harbor_factory.localval import ValidationError, grade
    tree = tmp_path / "reference"
    (tree / "src").mkdir(parents=True)
    with pytest.raises(ValidationError):
        grade(cfg, "unused-image", tree, tmp_path / "tests", tmp_path, "reference")
    assert (tree / "src").is_dir()          # nothing was deleted
