# Release audit — independent reproduction and hostile review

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
| VeriForge's own suite | 89 before the audit, **108 after** (+19 audit tests) | reproduced |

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
[CHALLENGE_PACKAGE.md](CHALLENGE_PACKAGE.md) so it can be mapped onto a required schema
if one is published.
