"""The validation engine must be able to say NO.

These tests build deliberately broken challenges over a tiny throwaway repository and
assert that each failure mode is caught and classified.
"""
import pytest

from veriforge.ingest import ingest
from veriforge.models import Challenge, GeneratedTests, PatchOp, TaskSpec
from veriforge.validate import _trivial_test_findings, run_pytest, validate_challenge

TEST_HEAD = "import calc\n\n\n"


@pytest.fixture()
def tiny(tmp_path):
    """A minimal repository with one module and one passing test."""
    (tmp_path / "calc.py").write_text(
        "def add(a, b):\n    return a + b\n"
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_calc.py").write_text(
        "import calc\n\n\ndef test_add():\n    assert calc.add(1, 2) == 3\n"
    )
    (tmp_path / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n")
    return ingest(str(tmp_path))


def _challenge(tests_src, patch_ops, task_id="VF-TEST-0001"):
    return Challenge(
        spec=TaskSpec(
            task_id=task_id, title="t", category="feature_implementation",
            difficulty="easy", problem_statement="p" * 200, business_context="b",
            existing_behavior="e", expected_behavior="x",
            functional_requirements=["a", "b", "c"],
            acceptance_criteria=["a" * 30] * 5, relevant_modules=["calc.py"],
        ),
        recipe="unit-test-recipe",
        patch=patch_ops,
        tests=GeneratedTests(path="tests/test_vf_generated.py", source=tests_src,
                             test_names=["test_mul"], scenario_kinds=["happy_path"]),
    )


GOOD_TESTS = TEST_HEAD + (
    "def test_mul():\n    assert calc.mul(3, 4) == 12\n\n\n"
    "def test_mul_zero():\n    assert calc.mul(3, 0) == 0\n\n\n"
    "def test_mul_negative():\n    assert calc.mul(-2, 5) == -10\n"
)
GOOD_PATCH = [PatchOp(op="append", path="calc.py",
                      new="\n\ndef mul(a, b):\n    return a * b\n")]


def test_a_well_formed_challenge_is_validated(tiny):
    v = validate_challenge(tiny, _challenge(GOOD_TESTS, GOOD_PATCH), repeats=2)
    assert v.verdict == "VALIDATED", v.reasons
    assert len(v.failing_on_baseline) == 3
    assert v.reference_acceptance.passed == 3
    assert v.reference_regression.passed == 1
    assert v.deterministic is True
    assert all(v.checks.values())


def test_rejects_a_task_the_baseline_already_satisfies(tiny):
    already = TEST_HEAD + "def test_add_still_works():\n    assert calc.add(2, 2) == 4\n"
    v = validate_challenge(tiny, _challenge(already, GOOD_PATCH), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["baseline_fails_as_expected"] is False
    assert any("already present" in r for r in v.reasons)


def test_rejects_a_reference_that_does_not_satisfy_the_tests(tiny):
    wrong = [PatchOp(op="append", path="calc.py",
                     new="\n\ndef mul(a, b):\n    return a + b\n")]
    v = validate_challenge(tiny, _challenge(GOOD_TESTS, wrong), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["reference_passes_acceptance"] is False
    assert any("fails" in r and "acceptance" in r for r in v.reasons)


def test_rejects_a_reference_that_regresses_existing_behaviour(tiny):
    breaking = [PatchOp(op="replace_once", path="calc.py",
                        old="    return a + b",
                        new="    return a * b\n\n\ndef mul(a, b):\n    return a * b")]
    v = validate_challenge(tiny, _challenge(GOOD_TESTS, breaking), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["no_regressions"] is False
    assert any("regress" in r for r in v.reasons)


@pytest.fixture()
def tiny_multi(tmp_path):
    """A repository whose suite spans several files, so removing one still collects."""
    (tmp_path / "calc.py").write_text(
        "def add(a, b):\n    return a + b\n\n\ndef div(a, b):\n    return a / b\n"
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_add.py").write_text(
        "import calc\n\n\ndef test_add():\n    assert calc.add(1, 2) == 3\n"
    )
    (tmp_path / "tests" / "test_div.py").write_text(
        "import calc\n\n\ndef test_div():\n    assert calc.div(6, 3) == 2\n\n\n"
        "def test_div_exact():\n    assert calc.div(9, 3) == 3\n"
    )
    (tmp_path / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n")
    return ingest(str(tmp_path))


DROP_TESTS = GOOD_PATCH + [PatchOp(
    op="replace_once", path="tests/test_div.py",
    old="import calc\n\n\ndef test_div():\n    assert calc.div(6, 3) == 2\n\n\n"
        "def test_div_exact():\n    assert calc.div(9, 3) == 3\n",
    new="# inconvenient tests quietly dropped\n")]

RENAME_TESTS = GOOD_PATCH + [PatchOp(
    op="replace_once", path="tests/test_div.py",
    old="def test_div():", new="def _disabled_test_div():")]


def test_an_honest_reference_still_passes_on_a_multi_file_suite(tiny_multi):
    v = validate_challenge(tiny_multi, _challenge(GOOD_TESTS, GOOD_PATCH), repeats=1)
    assert v.verdict == "VALIDATED", v.reasons
    assert v.checks["no_pre_existing_tests_removed"] is True


def test_rejects_a_reference_that_deletes_passing_tests(tiny_multi):
    """Deleting an inconvenient test must never satisfy 'no regressions'."""
    v = validate_challenge(tiny_multi, _challenge(GOOD_TESTS, DROP_TESTS), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["no_pre_existing_tests_removed"] is False
    assert any("removed 2 pre-existing test" in r for r in v.reasons)


def test_rejects_a_reference_that_renames_a_test_out_of_collection(tiny_multi):
    v = validate_challenge(tiny_multi, _challenge(GOOD_TESTS, RENAME_TESTS), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["no_pre_existing_tests_removed"] is False


def test_rejects_a_reference_that_wipes_the_entire_suite(tiny):
    """Destroying the whole suite is a rejection, not an environment error."""
    wipe = GOOD_PATCH + [PatchOp(
        op="replace_once", path="tests/test_calc.py",
        old="import calc\n\n\ndef test_add():\n    assert calc.add(1, 2) == 3\n",
        new="# suite removed\n")]
    v = validate_challenge(tiny, _challenge(GOOD_TESTS, wipe), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["no_pre_existing_tests_removed"] is False
    assert any("entire pre-existing suite" in r for r in v.reasons)


def test_rejects_a_patch_that_does_not_apply(tiny):
    bad = [PatchOp(op="replace_once", path="calc.py", old="not present", new="x")]
    v = validate_challenge(tiny, _challenge(GOOD_TESTS, bad), repeats=1)
    assert v.verdict == "REJECTED"
    assert v.checks["reference_patch_applies"] is False


def test_classifies_a_broken_test_module_as_an_environment_error(tiny):
    v = validate_challenge(tiny, _challenge("import nonexistent_third_party_pkg\n", GOOD_PATCH),
                           repeats=1)
    assert v.verdict in ("ENVIRONMENT_ERROR", "REJECTED")
    if v.verdict == "ENVIRONMENT_ERROR":
        assert any("could not be executed" in r for r in v.reasons)


def test_rejects_tests_that_cannot_discriminate(tiny):
    vacuous = TEST_HEAD + "def test_mul():\n    assert True\n"
    v = validate_challenge(tiny, _challenge(vacuous, GOOD_PATCH), repeats=1)
    assert v.verdict == "REJECTED"


def test_validation_leaves_the_source_repository_untouched(tiny):
    from pathlib import Path
    before = (Path(tiny.root) / "calc.py").read_text()
    files_before = sorted(p.name for p in Path(tiny.root).iterdir())
    validate_challenge(tiny, _challenge(GOOD_TESTS, GOOD_PATCH), repeats=1)
    assert (Path(tiny.root) / "calc.py").read_text() == before
    assert sorted(p.name for p in Path(tiny.root).iterdir()) == files_before


def test_run_pytest_reports_a_timeout_as_an_environment_failure(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_slow.py").write_text(
        "import time\n\n\ndef test_slow():\n    time.sleep(30)\n"
    )
    suite = run_pytest(str(tmp_path), "slow", ["tests/test_slow.py"], timeout=3)
    assert suite.environment_failure is True
    assert "timeout" in suite.note.lower()


def test_run_pytest_scrubs_credential_shaped_variables(tmp_path, monkeypatch):
    """Not just a fixed denylist: any credential-shaped NAME must be removed.

    Generated and candidate code runs in this environment; an unlisted provider's key
    must not be handed to it.
    """
    import json
    for name, value in {
        "ANTHROPIC_API_KEY": "sk-a", "STRIPE_SECRET_KEY": "sk_live_1",
        "DB_PASSWORD": "hunter2", "MY_SERVICE_TOKEN": "tok_9",
        "AWS_SESSION_TOKEN": "aws_s", "NPM_AUTH_TOKEN": "npm_1",
    }.items():
        monkeypatch.setenv(name, value)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_dump.py").write_text(
        "import os, json, pathlib\n\n\ndef test_dump():\n"
        "    names = ['ANTHROPIC_API_KEY', 'STRIPE_SECRET_KEY', 'DB_PASSWORD',\n"
        "             'MY_SERVICE_TOKEN', 'AWS_SESSION_TOKEN', 'NPM_AUTH_TOKEN']\n"
        "    pathlib.Path('leak.json').write_text(\n"
        "        json.dumps({n: os.environ.get(n) for n in names}))\n"
        "    pathlib.Path('env.json').write_text(json.dumps(sorted(os.environ)))\n"
    )
    suite = run_pytest(str(tmp_path), "scrub", ["tests/test_dump.py"])
    assert suite.passed == 1, suite.stdout_tail[-500:]
    leaked = {k: v for k, v in json.loads((tmp_path / "leak.json").read_text()).items() if v}
    assert leaked == {}, f"credentials visible to sandboxed code: {sorted(leaked)}"
    # the environment must still be usable
    env = json.loads((tmp_path / "env.json").read_text())
    assert "PATH" in env and "VERIFORGE_SANDBOX" in env


def test_run_pytest_uses_the_interpreter_running_veriforge(tmp_path):
    """Validation must not depend on whatever `python3` resolves to on PATH.

    Inside a virtualenv those differ, and validating against the wrong interpreter
    silently invalidates both the result and the manifest's recorded pytest version.
    """
    import sys
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_interp.py").write_text(
        "import sys\n\n\ndef test_interpreter():\n"
        f"    assert sys.executable == {sys.executable!r}\n"
    )
    suite = run_pytest(str(tmp_path), "interp", ["tests/test_interp.py"])
    assert suite.passed == 1 and suite.failed == 0, suite.stdout_tail[-800:]


def test_recorded_command_contains_no_machine_specific_paths(tmp_path):
    """Stored artefacts must stay portable: no venv or temp paths in the command."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    suite = run_pytest(str(tmp_path), "portable", ["tests/test_ok.py"])
    joined = " ".join(suite.command)
    assert joined.startswith("python -m pytest")
    assert "/" not in joined.split("--junitxml")[0].replace("python -m pytest", "")
    assert "--junitxml=<tmp>" in joined


def test_run_pytest_scrubs_api_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_env.py").write_text(
        "import os\n\n\ndef test_no_key():\n"
        "    assert os.environ.get('ANTHROPIC_API_KEY') is None\n"
        "    assert os.environ.get('VERIFORGE_SANDBOX') == '1'\n"
    )
    suite = run_pytest(str(tmp_path), "env", ["tests/test_env.py"])
    assert suite.passed == 1 and suite.failed == 0


# --- static test-quality safeguards ------------------------------------------
def _findings(src):
    return _trivial_test_findings(_challenge(src, []))


def test_safeguard_flags_a_test_without_assertions():
    assert any("without assertions" in f for f in _findings("def test_x():\n    pass\n"))


def test_safeguard_flags_a_vacuous_assert():
    assert any("vacuous" in f for f in _findings("def test_x():\n    assert True\n"))


def test_safeguard_flags_external_network_calls():
    src = "import requests\n\n\ndef test_x():\n    assert requests.get('http://x').ok\n"
    assert any("external service" in f for f in _findings(src))


def test_safeguard_flags_unseeded_randomness():
    src = "import random\n\n\ndef test_x():\n    assert random.random() < 2\n"
    assert any("randomness" in f for f in _findings(src))


def test_safeguard_flags_wall_clock_dependence():
    src = "import time\n\n\ndef test_x():\n    assert time.time() > 0\n"
    assert any("wall-clock" in f for f in _findings(src))


def test_safeguard_accepts_a_sound_module():
    assert _findings(GOOD_TESTS) == []
