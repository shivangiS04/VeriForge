# VeriForge

**From existing codebases to execution-verified engineering challenges.**

VeriForge ingests a real repository, understands it statically, and emits coding
challenges that are *proved* rather than asserted. For every challenge it produces a
candidate-facing task specification, a working reference implementation, an independent
acceptance test suite — and then runs all of it in isolated snapshots to prove that the
tests fail on the untouched repository, pass on the reference, break nothing that already
worked, and do the same thing twice.

A challenge that cannot produce that evidence is rejected. **No task is marked valid
because a language model said so.**

![VeriForge dashboard](docs/screenshots/dashboard.png)

---

## Quick start

```bash
git clone <this repo> && cd VeriForge
python3 -m pip install -r requirements.txt     # pytest + fastapi/uvicorn + flask

python3 scripts/demo.py                        # the whole pipeline, ~60 seconds
python3 -m uvicorn web.server:app --port 8000  # then open http://127.0.0.1:8000
```

Python 3.9+ (developed and measured on 3.11.4). No API key is required: the default
generator is an offline, analyzer-grounded engine. No Docker, no database, no build step.

---

## Measured results

From a clean run of `python3 -m veriforge generate` over the bundled demo repository
(`fixtures/shopcart`, a 829-LOC Flask commerce API with 30 of its own tests). The full
machine-generated version is committed at [`runs/<run_id>/REPORT.md`](runs).

| Metric | Measured |
| --- | --- |
| Tasks generated / validated / rejected | 6 / 6 / 0 |
| Acceptance test functions (cases after parametrisation) | 95 (109) |
| Cases failing on the untouched baseline | 73 |
| Pre-existing tests re-run against the references | 180 (30 × 6, all passing) |
| Tasks whose repeat run matched exactly | 6 / 6 |
| Mean pairwise similarity (max) | 0.051 (0.188), threshold 0.55 — 0 near-duplicates |
| Distinct engineering categories / difficulties | 6 / 3 |
| Repository files touched across the set | 9 |
| End-to-end wall clock | ~20 s |
| VeriForge's own test suite | 89 passing |

| Task | Category | Difficulty | Cases | Fail on baseline | Pass on reference | Quality |
| --- | --- | --- | --- | --- | --- | --- |
| Support discount codes during pricing and checkout | feature_implementation | medium | 19 | 17 | 19 | 87.97 |
| Validate cart item quantities before reserving inventory | data_validation | easy | 22 | 10 | 22 | 96.32 |
| Fix oversell: reservations ignore units already reserved | bug_fix | medium | 14 | 8 | 14 | 95.35 |
| Paginate the product listing endpoint | api_enhancement | medium | 21 | 19 | 21 | 96.42 |
| Make order placement idempotent under client retries | integration | hard | 17 | 12 | 17 | 93.92 |
| Stop charging shipping on digital-only orders | edge_case_handling | medium | 16 | 7 | 16 | 93.80 |

---

## The pipeline

```
repository (path | git URL | archive)
      │
      ▼
┌──────────────────────┐  .gitignore-aware walk, secret/binary exclusion,
│ 1 Ingestion          │  language + framework + dependency + entrypoint detection,
│   veriforge/ingest   │  test-framework discovery, SHA-256 content hash
└──────────┬───────────┘
           ▼
┌──────────────────────┐  AST parse: functions, classes, methods, decorators,
│ 2 Analysis           │  Flask/FastAPI routes, imports, call edges, conventions.
│   analysis/          │  Nothing in the target repository is imported or executed.
└──────────┬───────────┘
           ▼
┌──────────────────────┐  Shape-matched recipes bind to *verified source anchors*.
│ 3 Task generation    │  A recipe that cannot find its anchors declares itself
│   recipes/           │  inapplicable rather than emitting an unvalidatable task.
└──────────┬───────────┘
           ▼
┌──────────────────────┐  4 Reference solution  — anchored patch ops + unified diff
│ 4,5 Solution + tests │  5 Acceptance tests    — behaviour-level, never implementation
└──────────┬───────────┘
           ▼
┌──────────────────────┐  baseline snapshot → existing suite green?
│ 6 Validation         │  + acceptance tests  → at least one MUST fail
│   veriforge/validate │  reference snapshot + patch → existing suite still green?
│                      │  + acceptance tests  → ALL must pass
│                      │  run again           → identical outcomes?
└──────────┬───────────┘
           ▼
┌──────────────────────┐  7 Quality score (8 explained components, execution-gated)
│ 7,8,9 Score, vary,   │  8 Variation (text + file-overlap + category similarity)
│       package        │  9 Packaging (candidate bundle ≠ reference bundle)
└──────────┬───────────┘
           ▼
     evaluation runner  — run a candidate's patch against the hidden suite
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design in detail.

---

## Commands

```bash
# inspect what the engine understands about a repository
python3 -m veriforge ingest  [SOURCE]
python3 -m veriforge recipes [SOURCE]      # which recipes bind, and why
python3 -m veriforge providers             # generation provider availability

# generate + validate + score + package
python3 -m veriforge generate [SOURCE] [--provider deterministic|anthropic]
                                        [--recipe ID]... [--repeats N] [--timeout S]

# evidence
python3 -m veriforge runs                  # list stored runs
python3 -m veriforge report                # the latest run's validation report
python3 -m veriforge replay                # re-execute stored artefacts; verifies the hash

# grade a candidate (a coding agent, or a person) against a challenge's hidden suite
python3 -m veriforge evaluate TASK_ID --diff path/to/candidate.diff
python3 -m veriforge evaluate TASK_ID --solution-dir path/to/modified/repo
```

`SOURCE` defaults to `fixtures/shopcart`. It accepts a local path, an `https://`/`git@`
Git URL (shallow-cloned) or a `.zip`/`.tar.gz` archive (extracted with traversal checks).

`make help` lists the same workflows as Make targets.

---

## What a challenge contains

```
runs/<run_id>/challenges/<TASK-ID>/
├── candidate/            what a candidate or coding agent is given
│   ├── TASK.md           problem, business context, current vs required behaviour,
│   │                     functional + non-functional requirements, acceptance criteria,
│   │                     constraints, assumptions, scope, grounded symbols
│   └── task.json         the same, machine-readable
├── reference/            withheld from candidates
│   ├── patch.json        anchored, replayable patch operations
│   ├── patch.diff        the same change as a git-applyable unified diff
│   ├── tests/*.py        the hidden acceptance suite
│   └── tests_meta.json   install path, test names, scenario classes
├── validation.json       every suite run, per-test outcome, command and check
├── quality.json          8 scored components, each with its reason and weight
└── provenance.json       content hash, provider, template version, timestamps
```

A test asserts that the candidate bundle contains no `diff --git` and no `def test_`, so
the reference solution cannot leak into the task statement.

---

## Why the validation is the product

Any model can write a plausible task. The hard part is knowing it is *real*. VeriForge
refuses a challenge unless execution says otherwise, and its own test suite proves each
refusal works — `tests/test_validate.py` builds deliberately broken challenges and
asserts they are caught:

| Failure mode | Verdict |
| --- | --- |
| The baseline already satisfies the requirement | `REJECTED` — "the behaviour is already present" |
| The reference implementation does not pass its own acceptance tests | `REJECTED` |
| The reference breaks a pre-existing test | `REJECTED` — names the regressed tests |
| The reference patch no longer applies | `REJECTED` |
| Tests are vacuous, assertion-free, networked, time- or randomness-dependent | `REJECTED` |
| pytest times out, or the tests cannot be collected | `ENVIRONMENT_ERROR`, never counted as evidence |

Environment failures are classified separately from test failures, so a broken toolchain
is never reported as validation evidence.

---

## Generation providers

| Provider | Default | Model calls | Produces |
| --- | --- | --- | --- |
| `deterministic` | yes | none | Everything: grounded prose, reference patch, acceptance tests |
| `anthropic` | opt-in | yes | **Prose fields only** — problem statement, business context, and up to three extra criteria explicitly labelled `[prose-only … not machine-verified]` |

The executable artefacts are always produced by the analyzer-grounded recipe engine and
always proved by execution; a model can change how a task *reads*, never whether it is
valid. Every spec records its `prose_source`, so template output is never presented as
live model output. If a live call fails, the run degrades to template prose and says so
in the artefact.

Set `ANTHROPIC_API_KEY` to enable the live provider. Keys are stripped from the
environment of every validation subprocess (`tests/test_validate.py` asserts this).

---

## Running VeriForge against your own repository

```bash
python3 -m veriforge recipes /path/to/your/repo    # see what binds
python3 -m veriforge generate /path/to/your/repo
```

The ingestion and validation engines are repository-agnostic. The bundled recipe library
is shape-matched: each recipe binds only when the exact source anchors it needs are
present, so an unfamiliar repository yields *fewer* tasks rather than invalid ones — and
the run's `rejected` table says precisely which recipes did not bind and why. Adding a
recipe means implementing `bind`, `spec`, `patch` and `tests` in `veriforge/recipes/`;
the validation, scoring, variation and packaging stages are generic.

---

## Known limitations

These are stated plainly because the alternative is overclaiming.

- **Isolation is process-level, not a security sandbox.** Snapshots are temporary
  directories; commands run as subprocesses with a timeout, a scrubbed environment and a
  fixed working directory. The original working tree is never executed against or
  modified (`tests/test_validate.py` asserts this). Untrusted candidate patches from the
  open internet should still be run in a container or VM.
- **Symbol-level analysis is Python-only.** Other languages are ingested, inventoried and
  hashed, but no recipes target them yet.
- **The recipe library is shape-matched, not open-ended.** Six recipes ship. A repository
  that matches none produces a run with zero challenges and an explicit rejection table —
  honest, but not useful without new recipes.
- **Generated prose is deterministic by default, not creative.** With `--provider
  anthropic` the narrative becomes model-authored and therefore stochastic. VeriForge
  guarantees deterministic *validation and replay of stored artefacts*, not deterministic
  regeneration.
- **One expiry-dated fixture depends on the system clock** (the expired discount code
  assumes a current date after 2020).
- **Acceptance criteria are verified as a set.** The hidden suite proves the criteria
  collectively; VeriForge does not claim a one-to-one criterion-to-test mapping, and the
  evaluation output says so.
- **No concurrency testing.** The oversell bug is a logic defect; VeriForge does not
  generate tests for genuine race conditions.

---

## Repository layout

| Path | Contents |
| --- | --- |
| `veriforge/ingest.py` | Repository intelligence: walk, exclude, detect, hash |
| `veriforge/analysis/` | Python AST analysis (no target code is imported) |
| `veriforge/recipes/` | Recipe framework + six shape-matched task generators |
| `veriforge/patching.py` | Anchored patch ops, dry-run, unified-diff rendering |
| `veriforge/validate.py` | The validation engine |
| `veriforge/scoring.py` | Explainable, execution-gated quality score |
| `veriforge/variation.py` | Similarity, near-duplicate detection, diversity metrics |
| `veriforge/generate.py` | Pipeline orchestration and artefact packaging |
| `veriforge/evaluate.py` | Candidate evaluation runner and deterministic replay |
| `veriforge/cli.py` | `python3 -m veriforge …` |
| `web/` | FastAPI dashboard (no build step, vanilla JS) |
| `fixtures/shopcart/` | The demo target repository: a Flask commerce API + 30 tests |
| `tests/` | VeriForge's own suite — 89 tests |
| `demo/candidates/` | Deliberately partial solutions, for the evaluation demo |
| `runs/` | Committed evidence from a real run |

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — design, data model, decisions
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — a five-minute walkthrough
- [HACKATHON_SUBMISSION.md](HACKATHON_SUBMISSION.md) — problem, solution, differentiation
