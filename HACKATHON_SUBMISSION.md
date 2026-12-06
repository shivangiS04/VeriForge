# VeriForge — Innodata AI Hackathon 2026, Coding Task Factory

**From existing codebases to execution-verified engineering challenges.**

A reusable factory that turns a real repository into coding challenges whose validity is
*proved by execution*, not asserted by a model.

---

## 1 · The problem

The brief asks for a system that generates realistic development tasks from an existing
codebase, with acceptance criteria, a working reference implementation, automated tests,
and evidence that each task is valid, distinct and reproducible.

The hard part is not writing a task. Any model will write a convincing one. The hard part
is that a generated challenge fails silently in three ways, and all three look fine on
paper:

1. **The requirement is already satisfied.** The "challenge" is a no-op and anyone
   solving it has nothing to do.
2. **The reference solution does not work.** Prose that reads like a solution is not a
   solution. Nobody ran it.
3. **The tests do not discriminate.** They pass regardless of what the candidate writes,
   or they assert internals and reject correct alternative implementations.

A challenge factory that cannot detect these is a question generator with extra steps.

## 2 · The solution

VeriForge runs a nine-stage pipeline, and stage six is the product:

```
ingest → analyse → generate task → reference solution → independent tests
       → VALIDATE BY EXECUTION → score → measure variation → package → evaluate candidates
```

For every challenge, in isolated snapshots of the repository:

| Proof obligation | How it is discharged |
| --- | --- |
| The repository starts healthy | run its own suite on an untouched snapshot |
| The behaviour really is absent | run the generated tests on that untouched snapshot — **at least one must fail** |
| The reference really works | apply the patch to a second snapshot; **all generated tests must pass** |
| Nothing that worked is broken | re-run the pre-existing suite and compare per-test outcome maps |
| The result is stable | run the acceptance suite again and require identical outcomes |

Fail any obligation and the challenge is `REJECTED` with the reason. A broken toolchain
is a third verdict, `ENVIRONMENT_ERROR`, and is never counted as evidence.

**No task is marked valid because a language model said so.**

## 3 · What is actually built and working

- **Repository intelligence engine** — local path, Git URL or archive; `.gitignore`-aware
  walking with secret, binary and vendor exclusion; language, framework, dependency,
  entrypoint and test-framework detection; Python AST analysis producing symbols, routes
  and call edges; SHA-256 content hash. The target's code is never imported or executed.
- **Grounded task generation** — six recipes spanning six engineering categories, each
  binding to *verified source anchors* in the real repository and emitting a 15-section
  specification grounded in real paths, symbols, routes and constants.
- **Working reference solutions** — anchored, all-or-nothing patch operations plus a
  git-applyable unified diff. Every one executes and passes its own suite.
- **Independent test generation** — 95 test functions (109 cases) asserting observable
  behaviour only: HTTP status codes, response bodies, persisted rows, inventory counts.
  Static safeguards reject vacuous, networked, time- or randomness-dependent suites.
- **Validation engine** — the five-step sequence above, per-test outcomes parsed from
  JUnit XML, subprocess isolation with timeouts and a scrubbed environment.
- **Explainable quality scoring** — eight weighted components, each with the sentence
  that justifies it, and a hard gate: the score can never promote a challenge that failed
  execution.
- **Variation engine** — blended text, file-overlap and category similarity with
  near-duplicate detection and diversity metrics.
- **Reproducibility** — deterministic task IDs, a full provenance manifest, and
  `veriforge replay`, which re-executes stored artefacts against the pinned content hash.
- **Evaluation runner** — grade any candidate patch (a coding agent's or a person's)
  against a challenge's hidden suite.
- **Dashboard** — FastAPI + vanilla JS, no build step: live pipeline, repository
  intelligence, challenge cards, a seven-tab evidence drawer, variation heatmap and the
  evaluation runner.
- **108 tests of VeriForge itself**, including tests that prove the validator rejects
  broken challenges, that archive extraction cannot escape, and that credentials never
  reach sandboxed code.

## 4 · What differentiates it

**Verification-first, not generation-first.** The validator is the centre of the system,
and it is tested adversarially. `tests/test_validate.py` constructs deliberately broken
challenges and asserts each is caught: a task the baseline already satisfies, a reference
that fails its own tests, a reference that regresses existing behaviour, a patch that no
longer applies, and a vacuous suite. A factory that has never been shown refusing
anything has not demonstrated judgement.

**Anchored patches, so grounding is structural rather than hoped for.** A recipe binds
only when its exact source anchors appear exactly once in the real file. Generated
patches are therefore guaranteed-appliable by construction, and an unfamiliar repository
yields *fewer* challenges rather than broken ones — with a rejection table saying which
recipes did not bind and why.

**Scoring that cannot overrule execution.** Quality and validity are kept apart on
purpose. A 96/100 challenge whose reference fails its tests is banded
`GATED - execution verdict REJECTED`. There is a test for that.

**Honest reproducibility.** LLM generation is stochastic, so we do not claim deterministic
regeneration. We claim — and demonstrate — deterministic validation and replay of stored
artefacts, verified against a content hash.

**Honest provider labelling.** The default generator is offline and analyzer-grounded.
The optional Anthropic provider rewrites *prose fields only*; model-added criteria are
labelled `[prose-only … not machine-verified]`, a failed call degrades to template prose
and says so in the artefact, and every spec records its `prose_source`. Fixture output is
never presented as live AI output.

**We audited ourselves and published the result.** Before submitting, every headline
number was recomputed from raw artefacts in a clean virtualenv on *newer* dependency
versions (pytest 9.2, Flask 3.1, FastAPI 0.165), and the validator was attacked
deliberately. Six genuine defects were found and fixed — including one real validation
hole where a reference patch that **deleted** passing tests still satisfied the "no
regressions" check, and one security hole where a crafted archive escaped extraction via
a symlink member. All six are written up in [docs/AUDIT.md](docs/AUDIT.md) rather than
quietly patched.

**The factory is also an evaluation harness.** The artefacts that prove a challenge is
real also grade a coding agent's attempt at it, and we ship two deliberately partial
candidates to show the hidden suites discriminating.

## 5 · Measured results

Single clean run over `fixtures/shopcart` (829 LOC Flask commerce API, 30 of its own
tests). The machine-generated report is committed at `runs/<run_id>/REPORT.md`.

| Metric | Measured |
| --- | --- |
| Tasks generated / validated / rejected | **6 / 6 / 0** |
| Acceptance test functions (cases) | **95 (109)** |
| Cases failing on the untouched baseline | **73 of 109 (67%)** |
| Pre-existing tests re-run against references | **180** (30 × 6, all passing) |
| Repeat runs matching exactly | **6 / 6** |
| Mean pairwise similarity (max) | **0.051** (0.188) vs a 0.55 threshold |
| Near-duplicate pairs | **0** |
| Categories / difficulties / files touched | **6 / 3 / 9** |
| Distinct test scenario classes | **21** |
| End-to-end wall clock | **~20 s** |
| VeriForge's own test suite | **108 passing** (89 + 19 from the release audit) |

| Challenge | Category | Diff. | Cases | Fail → Pass | Regression | Quality |
| --- | --- | --- | --- | --- | --- | --- |
| Support discount codes during pricing and checkout | feature_implementation | medium | 19 | 17 → 19 | 30 ok | 87.97 |
| Validate cart item quantities before reserving inventory | data_validation | easy | 22 | 10 → 22 | 30 ok | 96.32 |
| Fix oversell: reservations ignore units already reserved | bug_fix | medium | 14 | 8 → 14 | 30 ok | 95.35 |
| Paginate the product listing endpoint | api_enhancement | medium | 21 | 19 → 21 | 30 ok | 96.42 |
| Make order placement idempotent under client retries | integration | hard | 17 | 12 → 17 | 30 ok | 93.92 |
| Stop charging shipping on digital-only orders | edge_case_handling | medium | 16 | 7 → 16 | 30 ok | 93.80 |

Evaluation runner, measured: the stored reference patch passes **6/6** challenges
(109/109 cases). Two deliberately partial candidates fail, each caught by the specific
edge case it missed — the digital-shipping attempt passes 14/16 and is caught by
`test_threshold_is_assessed_on_the_physical_subtotal`; the quantity-validation attempt
passes 12/22 and is caught by the type, maximum and ordering tests.

The validator has also rejected real defects during development: an early
quantity-validation challenge was refused because its own test tried to reserve 99 units
of a 60-unit SKU. That is the system working.

## 6 · Practical impact

- **Engineering hiring** — generate take-home tasks from a team's own codebase, with the
  grading suite built in, instead of the same recycled puzzles.
- **Coding-agent benchmarking** — SWE-bench-style evaluation on *your* repository, with
  challenges that are provably non-trivial and provably solvable. Point the evaluation
  runner at an agent's patch and get per-test results, regression status and diagnostics.
- **Onboarding and training** — graduated, validated exercises in the codebase a new
  engineer is about to work in.
- **Regression-test seeding** — the bug-fix recipe demonstrates the general shape:
  reproduce a defect, prove the reproduction, ship the fix with it.

Run time is about 3.5 seconds per fully validated challenge on a laptop, so a nightly job
over a real repository is realistic.

## 7 · Honest limitations

Stated here rather than discovered by a judge:

- Isolation is process-level — separate temporary snapshots, subprocess timeouts, a
  credential-scrubbed environment, and the original tree is never executed against or
  modified. There is no filesystem, network or syscall confinement. It is **not a
  security sandbox**; untrusted public submissions belong in a container.
- Symbol-level analysis is Python-only. Other languages are ingested and inventoried but
  have no recipes.
- The recipe library is shape-matched, not open-ended: six recipes ship, bound to
  verbatim source anchors. Measured boundary — recipes survive a package rename and
  unrelated added code (6/6 still bind), but a reworded docstring inside an anchored
  region disables that one recipe (5/6), and an unrelated repository yields 0/6 with a
  rejection table naming every missing module and anchor. This is the biggest
  limitation; it is coupling, not merely strictness.
- **No organiser-supplied starter repository, interface specification or task schema was
  present in this workspace**, so none was integrated against. The pipeline accepts any
  local path, Git URL or archive, and `docs/CHALLENGE_PACKAGE.md` documents the package
  format so it can be mapped onto a required schema if one is published.
- **No live model call was exercised in the committed evidence** — no API key was
  available. Every stored artefact came from the offline deterministic provider and
  records that in its `prose_source` field.
- Deterministic validation and replay are guaranteed; deterministic *prose regeneration*
  under a live model is not, and we do not claim it.
- Acceptance criteria are verified collectively by the hidden suite; there is no
  one-to-one criterion-to-test mapping, and the evaluation output says so.
- One fixture (the expired discount code) depends on the system clock.
- No true concurrency testing.

## 8 · Reproduce it

```bash
python3 -m pip install -r requirements.txt

python3 scripts/demo.py                        # the whole pipeline with measured output
python3 scripts/prove_one_challenge.py         # RAW pytest output behind one claim
python3 -m veriforge generate                  # generate + validate + score + package
python3 -m veriforge report                    # the machine-generated validation report
python3 -m veriforge replay                    # re-execute stored artefacts
python3 -m pytest tests/                       # 108 tests of VeriForge itself
python3 -m uvicorn web.server:app --port 8000  # dashboard
```

- [README.md](README.md) — installation, commands, layout, limitations
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — design and decisions
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — the five-minute walkthrough
- [docs/AUDIT.md](docs/AUDIT.md) — independent reproduction and the six fixed defects
- [docs/CHALLENGE_PACKAGE.md](docs/CHALLENGE_PACKAGE.md) — challenge package schema
- `runs/<run_id>/` — committed evidence from a real run
