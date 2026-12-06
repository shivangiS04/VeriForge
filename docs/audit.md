# VeriForge audit

**Part I** audits the Harbor task factory and the committed Click dataset (the
competition submission). **Part II** is the earlier release audit of the offline
engine, unchanged.

All evidence paths below are relative to `runs/harbor/harbor_20261206T154213Z_57d9ac6c/` unless stated otherwise.

---

# Part I — Harbor task factory

## 1. What was executed, and what was not

| Claim | Executed? | Evidence |
| --- | --- | --- |
| Baseline checkout at the approved SHA, verified | yes | `baseline.json`, `baseline_after_run.json` |
| Upstream Click suite green at the baseline (`python -m pip install -e . pytest; python -m pytest`) | yes: on the host (Python 3.12.2 venv: 2433 passed, 25 skipped, 1 xfailed, exit 0) and inside the task image (2434 passed, 24 skipped, 1 xfailed, 0 failed) | `baseline_suite.json`, `logs/baseline_upstream_suite.log` |
| Docker image builds | yes (Docker 29.5.2, Colima, arm64) | `logs/environment_build.log` |
| `harbor lint`, Harbor `Task()` loader | yes, Harbor 0.25.0 | `harbor_static.json` |
| `harbor run -a nop` ×5, `harbor run -a oracle` ×5 | yes, 10 runs + 5 probe runs | `harbor_runs.json`, `harbor-jobs/` |
| Mutation testing | yes, 43 mutants in the task image | `tasks/*/mutation.json` |
| Replay with byte-identical regeneration and repeated Harbor runs | yes | `replay_harbor.json` |
| Live LLM generation | **no**: `ANTHROPIC_API_KEY` was not set | `summary.json` → `generation.live_model_calls: false` |
| amd64 execution | **no**: only arm64 was available | — |
| A real coding agent (e.g. claude-code) solving a task | **no**: out of scope; only nop, oracle and the probe were run | — |

## 2. Security and integrity checklist

| Risk | Control | How it was checked |
| --- | --- | --- |
| Unpinned source checkout | Fetch by full SHA only; the Dockerfile asserts `rev-parse HEAD == SHA` and removes the remote; the CLI refuses a non-approved `--base-commit` | `baseline.json`; `test_factory_refuses_a_non_approved_commit`; Dockerfile |
| Later upstream history visible to the agent | Shallow fetch of one commit; remote removed | Dockerfile; probe: `git_head` = SHA, clean |
| Hidden test leakage | Tests live only in `tests/`, uploaded by Harbor to the separate verifier container after the agent phase | probe inside the agent container: `/tests` absent, no `grade.py`, manifest or `test_*` file anywhere on the filesystem (5/5); `harbor lint --select ALL` rule `agent-image-test-leak` clean; unit test for `instruction.md` leaks |
| Reference solution leakage | `solution/` is uploaded only for the oracle agent | probe: `/solution` absent, no `reference.patch` / `solve.sh` on the filesystem (5/5) |
| Agent tampering with the grader | Separate-mode verifier: fresh container from the baseline image; only `/app/src` is carried over, through Harbor's sanitising tar filter; upstream tests, grader and installed packages come from the pristine image | `task.toml`; Harbor 0.25.0 `trial/artifact_handler.py` (read) |
| Running untrusted code as root | `[agent] user = "agent"` (uid 1000) | probe: uid 1000 (5/5); `harbor lint --select ALL` rule `root-agent` clean |
| Network access at test time | `no-network` for the environment and the verifier | probe: HTTPS to pypi.org and github.com, and HTTP to example.com, all blocked (5/5); see §3 |
| Secret leakage | No credentials in source, prompts, images, packages or evidence; the API key is read only from the environment; home paths redacted from evidence | probe: the only credential-like env name is `GPG_KEY` (the python image's public release-signing fingerprint); `REDACTIONS.md` |
| Unsafe shell interpolation | No `shell=True` anywhere; subprocesses take argument lists; the container `sh -c` script quotes every path with `shlex.quote` | `grep -rn "shell=True"` → none (see §5, item 9) |
| Uncontrolled subprocess execution | Every subprocess has a timeout; local containers run `--network none --pids-limit 512` with the source mounted read-only | `container.py`, `localval.py` |
| Archive traversal | Packages contain no archives; trees come from local `git archive`; Harbor transfers artifacts with its own `tarfile` data filter; the legacy ingester refuses link, absolute and `..` members (Part II, D4) | code review |
| Modification of baseline sources | Every task builds from a fresh export; container mounts are read-only; the checkout is re-verified after the run | `baseline_after_run.json`: same commit and tree, clean, content hash unchanged |
| Environment-only false positives | The full upstream suite must be green in the task image first; pass_to_pass contains only tests passing there before and after; nop must score exactly 0.0 | `baseline_suite.json`; nop rewards |
| Invalid Harbor configuration | `harbor lint` (default + ALL) and Harbor's own `Task()` loader | `harbor_static.json`: 0 findings, 5/5 loaded |
| Fabricated rewards | The verifier writes no reward on an environment failure; rewards are parsed from Harbor's own `result.json` | `test_grade_environment_failure_writes_no_reward`; `harbor_cli.parse_job` |

## 3. Network isolation: a measurement correction

The first probe reported outbound connections as **successful**. That was a measurement
error, not a sandbox failure. Harbor's Docker egress control (an nftables + gost
sidecar) redirects TCP egress into a local transparent proxy, so a bare
`socket.create_connection()` completes its handshake with the proxy whatever the
policy. The probe now makes real requests that need a response from the remote host:

| Target (from inside the agent container) | Result |
| --- | --- |
| `https://pypi.org/simple/` | blocked — `SSL: UNEXPECTED_EOF_WHILE_READING` |
| `https://github.com/` | blocked — `SSL: UNEXPECTED_EOF_WHILE_READING` |
| `http://example.com/` | blocked — `RemoteDisconnected` |
| DNS `pypi.org` | resolves (the sidecar deliberately permits the container resolver) |

DNS resolution is therefore possible from the sandbox. Data exfiltration over DNS was
not tested.

## 4. Verification of the verifier

- **Reward rules.** `tests/test_harbor_factory.py::test_grade_reward_rules` runs the
  packaged `grade.py` on a miniature repository: all pass → 1.0, feature absent → 0.0,
  half the feature tests → 0.5, a regression → 0.0, an unimportable package → 0.0.
  Invalid manifests → exit 3 and **no** `reward.txt`.
- **Partial rewards in practice.** Mutants of the real tasks score 0.9, 0.95, 0.45, 0.15
  and so on (`tasks/*/mutation.json`). The fractional rule fires on realistic, incomplete
  implementations, not only in unit tests.
- **Sensitivity.** All 20 semantic mutants and all 23 single-edit ablations are detected
  (reward < 1.0). Each record names the failing tests.
- **Determinism.** The reference was graded twice per task with identical per-test
  outcome maps (`tasks/*/local_validation.json`), and Harbor's oracle reproduced the
  local reward on all five tasks.

## 5. Defects found while building, and how they were caught

Each was caught by a check in the pipeline, which is why the checks exist.

1. **`git apply` silently applied nothing.** The workspace lives inside the VeriForge git
   repository, and `git apply` run from a subdirectory of a repository skips paths outside
   that subdirectory with exit 0. The byte-for-byte comparison of the patched tree caught
   it. Fix: the patched tree is its own repository, mirroring `/app` in the container.
2. **Three reference implementations broke upstream tests.** Adding a key to
   `Command.to_info_dict()` breaks `tests/test_info_dict.py` (exact equality) in 4 tests.
   Caught by the pass_to_pass measurement. Fix: no info-dict changes; the constraint is
   now stated in the instructions.
3. **A feature test passed on the baseline.** `aliases="st"` raises `TypeError` on the
   baseline too (an unknown keyword). Caught by the "every fail_to_pass test must fail on
   the baseline" gate. Fix: the test first proves a list is accepted.
4. **Deprecated test helper.** `CliRunner.isolated_filesystem` is deprecated in Click 8.5,
   and `filterwarnings = error` makes that a failure. Fix: `tmp_path` + `monkeypatch.chdir`.
5. **24 upstream failures in the first image.** `test_echo_via_pager` needs a `less`
   binary that `python:3.12-slim` lacks. Fixed in the image (not in Click), which made the
   in-image suite fully green.
6. **Isolation probe false positive** (§3).
7. **Broken Docker toolchain on the host.** Docker Desktop had been uninstalled, leaving
   dangling `docker` symlinks first on `PATH` and a `~/.docker/config.json` pointing at
   the removed credential helper and context. Colima and the docker CLI were installed
   through Homebrew; `scripts/harbor_env.sh` selects a working client and a private config
   without touching `~/.docker`; `veriforge harbor doctor` diagnoses it.
8. **Home-directory paths in Harbor's job records** (`config.json`, `lock.json`,
   `result.json`). Redacted after the run (`REDACTIONS.md`), and redacted automatically by
   the factory from now on.
9. **Unquoted paths in a container shell script** (`localval.run_pytest_report`). The
   paths were upstream test file names, not user input, but they are now `shlex.quote`d.

10. **Replay graded an empty tree.** The first `veriforge harbor replay --harbor` run
    reported the local *reference* grade as 0.0 on all five tasks, while package digests
    and the repeated Harbor runs (nop 0.0, oracle 1.0) matched. Cause: replay used the
    source tree's own directory as `grade()`'s log directory, which `grade()` empties
    first. The grader then saw no `src/` and correctly scored an unimportable package 0.0.
    Fix: separate log directory, plus a guard in `grade()` that refuses to overlap the
    graded tree (unit-tested). The replay was re-run from scratch; the faulty output was
    discarded rather than edited.

**Changes made while the committed run was in progress.** Items 8 (automatic redaction)
and 9, the post-run baseline check, and the LLM-synthesis wiring were edited into the
source while the run executed. The running process had already loaded the previous
modules, so the run used the earlier code for those parts. The post-run baseline check
was then executed separately (`baseline_after_run.json`, labelled as such) and the
redaction was applied once (`REDACTIONS.md`). None of these touch the package contents:
replay regenerates the packages with the final code and compares their digests
(`replay_harbor.json`).

## 6. Residual risks and limitations

- Docker isolation is a container boundary, not a VM. It runs as a non-root agent user
  with no network, but a kernel escape is out of scope.
- DNS works inside the sandbox (§3).
- `git`, `less` and `ca-certificates` come from Debian without version pins. Python
  packages and the base image are pinned; the image digest is a multi-arch index, and only
  arm64 was executed.
- Pass_to_pass selection is static (AST identifier matching plus invariant tests). It is
  broad (868–1,655 tests per task) but not a proof that every relevant behaviour is
  covered.
- The hidden tests were written alongside the reference implementations (authored
  recipes). Their independence from the reference rests on testing only public behaviour
  and on mutation results, not on separate authorship.

---

# Part II — release audit of the offline engine

This document records an adversarial audit of VeriForge performed against the committed
implementation: every headline number was re-derived from raw artefacts in a clean
virtual environment, and the validator was attacked deliberately. Six genuine defects
were found and fixed. They are listed here rather than quietly patched, because a
factory whose whole claim is "we verify by execution" has to show its own verification
being checked.

## 1. Independent reproduction

A clean `python3 -m venv` was created and `requirements.txt` installed into it. The
resolved versions were deliberately **newer** than the development environment — pytest
9.2.0, Flask 3.1.3, FastAPI 0.165.2, Starlette 1.10.0 against the original pytest 7.4.3 /
Flask 2.3.3 / FastAPI 0.104.1 — so the run doubles as a forward-compatibility check.

Every metric below was recomputed from the raw artefacts (`reference/tests/*.py` parsed
with `ast`, and each `validation.json`), **not** read out of `manifest.totals`.

| Claim | Independently measured | Verdict |
| --- | --- | --- |
| Tasks generated / validated / rejected | 6 / 6 / 0 | reproduced |
| Acceptance test **functions** (AST-counted) | 95 | reproduced |
| Acceptance test **cases** executed | 109 | reproduced |
| Cases failing on the untouched baseline | **73 of 109 (67%)** | reproduced |
| Reference passes on acceptance | 109 / 109 | reproduced |
| Regression **executions** | 180 = **30 unique tests × 6 tasks** | reproduced |
| Unique pre-existing tests | 30 | reproduced |
| Repeat runs with identical outcomes | 6 / 6 | reproduced |
| Mean / max pairwise similarity | 0.0511 / 0.1875 (threshold 0.55) | reproduced |
| Near-duplicate pairs | 0 of 15 pairs | reproduced |
| Categories / difficulties / files touched | 6 / 3 / 9 | reproduced |
| ShopCart's own suite | 30 passed | reproduced |
| VeriForge's own suite | 89 before the audit, **109 after** (+20 audit tests) | reproduced |

Per-task distribution, so the 73 is never presented as a single undifferentiated number:

| Task | Test fns | Cases | Fail on baseline | Pass on reference | Regression |
| --- | --- | --- | --- | --- | --- |
| `VF-DISCOUNT-CODES` | 19 | 19 | 17 | 19 | 30 |
| `VF-QUANTITY-VALIDATION` | 15 | 22 | 10 | 22 | 30 |
| `VF-INVENTORY-OVERSELL` | 14 | 14 | 8 | 14 | 30 |
| `VF-PRODUCT-PAGINATION` | 15 | 21 | 19 | 21 | 30 |
| `VF-CHECKOUT-IDEMPOTENCY` | 16 | 17 | 12 | 17 | 30 |
| `VF-DIGITAL-SHIPPING` | 16 | 16 | 7 | 16 | 30 |
| **Total** | **95** | **109** | **73** | **109** | **180** |

Counting conventions, stated so the numbers cannot be conflated:

- a **test function** is one `def test_*` in a generated module;
- a **case** is one executed test, after `@pytest.mark.parametrize` expansion;
- a **regression execution** is one pre-existing test run once against one reference —
  180 executions are 30 distinct tests re-run across 6 tasks, not 180 distinct tests.

## 2. Defects found and fixed

### D1 — `pytest tests/` failed on a clean install (P0)
`requirements.txt` omitted the HTTP client that `starlette.testclient` needs, so
collection of `tests/test_web.py` raised and **the entire suite aborted with zero tests
run** — exactly what a judge following the README would hit.
*Fixed:* dependency added, and `tests/test_web.py` now skips gracefully instead of
failing collection, so an optional dependency can never take the suite down again.

### D2 — validation ran a different Python than VeriForge (P0)
`validate.py` hardcoded `"python3"`. Inside a virtualenv — the documented install path —
that resolves to the *system* interpreter, so challenges were validated against packages
the operator never installed. It was invisible here only because the system Python also
happened to have pytest. It also corrupted provenance: a manifest recorded
`pytest 9.2.0` while the suites actually ran under `pytest 7.4.3`.
*Fixed:* suites run under `sys.executable`. The recorded command is normalised to
`python -m pytest …` so artefacts stay portable. Regression-tested by asserting the
subprocess reports the parent's `sys.executable`.

### D3 — deleting tests satisfied the "no regressions" check (P0, validation hole)
The regression comparison iterated the **reference** run's outcomes, so a pre-existing
test that passed on the baseline and was then *deleted or renamed out of collection*
simply never appeared and was never counted. A reference patch that implemented the
feature and silently dropped two of three passing tests was marked **VALIDATED**
(baseline 3 passing → reference 1 passing, `no_regressions=True`).
*Fixed:* a new `no_pre_existing_tests_removed` check treats a baseline-passing test that
is absent from the reference run as a regression, and wiping the suite entirely is now
`REJECTED` rather than misclassified as an environment error. Four adversarial
regression tests cover deletion, renaming, total wipe, and the honest case.

### D4 — archive extraction was escapable via symlink members (P0, security)
`_safe_extract` validated member *names* but not member *types*. An archive containing a
symlink pointing outside the destination, followed by a file written through it, escaped
the check and **overwrote a file outside the extraction directory** — demonstrated.
*Fixed:* link, hardlink and device members are refused outright; absolute names and `..`
components are rejected explicitly; `tarfile`'s `filter="data"` is used as an independent
second guard on Python 3.12+. Four security tests cover symlink, absolute-name and zip
link members, plus a benign archive that must still extract.

### D5 — credential scrubbing was a short fixed list (P1, security)
Only nine named variables were removed from the validation subprocess environment. A
realistic developer environment leaked `STRIPE_SECRET_KEY`, `DB_PASSWORD`,
`MY_SERVICE_TOKEN`, `AWS_SESSION_TOKEN` and `NPM_AUTH_TOKEN` to code running in the
"sandbox", while the README claimed API keys were stripped.
*Fixed:* credential-shaped variable **names** are now removed by pattern
(`KEY`/`TOKEN`/`SECRET`/`PASSWORD`/`CREDENTIAL`/`AUTH`…) in addition to the explicit
list, with `PATH`/`HOME`/`TMPDIR` preserved so suites still run. The documentation now
describes it as a denylist on a real environment, not an allowlist in a sandbox.

### D6 — committed artefacts embedded the author's home directory (P1)
Two tracked files carried `/Users/<name>/VeriForge/...`.
*Fixed:* stored source paths are written relative to the checkout (`fixtures/shopcart`)
and resolved back at replay/evaluation time. A test fails the build if any
`/Users/…` or `/home/…` path appears in stored artefacts.

### Checked and found sound
No `shell=True`, no `eval`/`exec`, every subprocess is an argument list; `git clone` is
reachable only through an `https://`/`git@`/`ssh://` scheme allowlist, so `ext::sh -c …`
and `--upload-pack=…` injection are refused as non-existent paths; patch paths are
resolved against the workspace root; anchor ambiguity is rejected (`count != 1`);
timeouts and collection errors are classified as `ENVIRONMENT_ERROR` and never counted
as evidence; validation never writes to the source tree.

## 3. Generalisation boundary, measured

The question "is zero tasks on an unrelated repository honest rejection or excessive
coupling?" was answered by perturbing the fixture and re-binding:

| Repository state | Recipes binding |
| --- | --- |
| Unmodified fixture | 6 / 6 |
| Package renamed `shopcart/` → `store/` | 6 / 6 |
| Unrelated function appended to `pricing.py` | 6 / 6 |
| One docstring line reworded **inside an anchored region** | 5 / 6 |
| `add_item` signature wrapped onto two lines | 5 / 6 |
| Unrelated small Python repository | 0 / 6 |

**Honest conclusion:** the recipes tolerate *structural* change (renaming, added code)
because paths and symbols are genuinely discovered, but they are coupled to the
*verbatim text* of the regions they patch. Zero tasks on an unrelated repository is
therefore real coupling, not merely strict rejection. What the design does guarantee is
that coupling fails **safely and per-recipe**: one broken anchor disables exactly one
recipe and never produces an unvalidatable challenge.

*Improvement made:* every recipe now declares its required roles and anchors, and
`missing_requirements()` reports exactly what is absent — surfaced in `veriforge
recipes`, in the run's rejection table and in the dashboard. Pointing VeriForge at a new
repository now tells you precisely which module or anchor is missing instead of a generic
"did not match". A test asserts the diagnostics agree with real binding, so they cannot
drift.

## 4. AI component — exactly what is and is not model-generated

Traced from source. The entire codebase contains **one** outbound network call site:
`veriforge/providers/base.py` → `urllib.request.urlopen` inside
`AnthropicProvider.refine_spec`, reachable only from `generate.py` when
`--provider anthropic` is selected **and** `ANTHROPIC_API_KEY` is set.

| Pipeline step | Source of output |
| --- | --- |
| Ingestion, analysis, recipe binding | deterministic (stdlib `ast`, no model) |
| Reference patch | deterministic recipe synthesis, bound to verified anchors |
| Acceptance tests | deterministic recipe synthesis |
| Validation, scoring, variation, packaging | deterministic execution |
| Problem statement, business context, ≤3 extra criteria | **optional** live model call |

No API key was available in this environment, so **no live model call was exercised** and
none is claimed. All committed evidence was produced by the offline deterministic
provider, and every `task.json` records `prose_source`
(`"deterministic-template (offline, no model call)"`), so fixture output can never be
mistaken for live generation. The failure path is tested: a model call that raises
degrades to template prose and records
`"deterministic-template (offline fallback; anthropic call failed: …)"`; model-added
criteria are suffixed `[prose-only … not machine-verified]`.

A judge with a key can reproduce the AI-assisted path with
`ANTHROPIC_API_KEY=… python3 -m veriforge generate --provider anthropic`; the verdict for
every challenge is still decided by execution, not by the model.

## 5. Organiser-supplied repository and task interface

Searched the workspace and the machine (`find`, Spotlight `mdfind` for "Innodata" and
"Coding Task Factory", plus a scan of `Downloads`/`Documents`/`Desktop` for archives and
git checkouts). **No organiser-provided starter repository, interface specification,
required task schema or API contract is present locally.** No integration was invented.

What exists instead, and is verified: the pipeline is repository-agnostic at its
entry point, so an organiser repository can be supplied at demo time with
`python3 -m veriforge generate /path/to/their/repo` (a local path, an `https://`/`git@`
Git URL, or a `.zip`/`.tar.gz` archive). `python3 -m veriforge recipes /path/to/their/repo`
reports in advance which recipes bind and exactly what is missing if they do not. The
challenge package format VeriForge emits is documented in
[challenge_package.md](challenge_package.md) so it can be mapped onto a required schema
if one is published.
