# VeriForge architecture

VeriForge has two layers. **Part I** is the Harbor v0.25.x coding-task factory that the
competition submission is built on: it reads `pallets/click` at the organiser-approved
commit and emits Harbor-native feature tasks. **Part II** is the original
verification-first engine (ingestion, AST analysis, anchored patches, variation, the
ShopCart demo), which Part I reuses and which remains available as an offline demo.

---

# Part I — Harbor task factory (`veriforge/harbor_factory/`)

## Pipeline

```
 configs/targets/click.json          (repository, approved SHA, license, pinned runtime)
            │
            ▼
 ┌──────────────────────┐   harbor --version == 0.25.x (separate Python 3.12 venv)
 │ 1 toolchain gate     │   docker server reachable
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐   git fetch --depth 1 origin <SHA>; checkout --detach
 │ 2 exact baseline     │   rev-parse HEAD == SHA, tree clean, origin, version 8.5.1,
 │   baseline.py        │   BSD-3-Clause; content hash; upstream main fetched to a
 └──────────┬───────────┘   separate ref for the novelty screen only
            ▼
 ┌──────────────────────┐   build environment/Dockerfile (pinned python:3.12-slim
 │ 3 environment image  │   digest, pinned pytest); run the full upstream suite inside
 │   + upstream suite   │   it, network off: must be 0 failed / 0 errors
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐   AST only (never imports Click): public API, classes,
 │ 4 repository map     │   methods, __init__ parameters, instance attributes, type
 │   repo_map.py        │   hierarchies, test conventions, docs headings, changelog,
 └──────────┬───────────┘   build config, TODO/FIXME/XXX notes
            ▼
 ┌──────────────────────┐   capability catalog (+ maintenance notes, + optional LLM
 │ 5 proposals          │   proposals as structured JSON); each grounded against the
 │   catalog.py         │   map: its integration points must exist
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐   grounding → scope (features only) → novelty at baseline
 │ 6 screening          │   and upstream (AST) → ranked, diversity-aware selection:
 │   screening.py       │   near-duplicates and unimplementable proposals rejected;
 └──────────┬───────────┘   exactly N selected or the run stops (no padding)
            ▼  per selected task, each from a fresh export of the same baseline
 ┌──────────────────────┐   anchored edits → git diff → reference.patch, re-applied
 │ 7 reference + tests  │   with `git apply` and compared byte-for-byte; static
 │   features/*.py      │   pass_to_pass candidates from changed symbols; baseline and
 │   localval.py        │   reference runs in the image decide both manifests
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐   `harbor task init` scaffold, then instruction.md,
 │ 8 Harbor package     │   task.toml, environment/Dockerfile, solution/{solve.sh,
 │   package.py         │   reference.patch}, tests/{test.sh, grade.py, vf_report.py,
 └──────────┬───────────┘   test_<feature>.py, fail_to_pass.json, pass_to_pass.json}
            ▼
 ┌──────────────────────┐   the package's own verifier in the image: baseline → 0.0,
 │ 9 local proof        │   reference → 1.0 twice (identical per-test outcomes);
 │   + mutation testing │   semantic mutants and every single-edit ablation of the
 └──────────┬───────────┘   reference must score < 1.0
            ▼
 ┌──────────────────────┐   harbor lint (default and --select ALL); Harbor's own
 │ 10 Harbor static     │   Task() / TaskConfig / TaskPaths loader
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐   harbor run -p <task> -a nop    -k 1 -o <jobs> --no-delete -y
 │ 11 Harbor execution  │   harbor run -p <task> -a oracle -k 1 -o <jobs> --no-delete -y
 │   harbor_cli.py      │   harbor run -p <task> -a veriforge_probe:IsolationProbeAgent …
 └──────────┬───────────┘
            ▼
 ┌──────────────────────┐   variation from artefacts (changed symbols, test API usage,
 │ 12 reports           │   acceptance text, interactions, category); summary.json,
 └──────────────────────┘   REPORT.md, dataset_manifest.json; replay.py
```

## Key design decisions

**One approved commit, fetched by SHA.** `baseline.py` never clones a branch: it
initialises an empty repository, fetches exactly the approved SHA with `--depth 1`, and
checks it out detached. A mismatch on HEAD, a dirty tree, a different origin, version or
license fails the run. The CLI refuses a `--base-commit` that differs from the one in
`configs/targets/click.json`. The task Dockerfile does the same inside the image and
drops the remote, so no later upstream history is present for an agent to read.

**Harbor is a tool, not a library.** Harbor 0.25.0 requires Python ≥ 3.12; VeriForge
runs on 3.11. Harbor is installed in `.venv-harbor/` and driven only through its CLI and
its own interpreter (`harbor task init`, `harbor lint`, `Task(path)` for validation,
`harbor run`). Nothing in `veriforge/` imports `harbor`.

**Separate-mode verifier.** Read in the 0.25.0 source: in `shared` mode the verifier runs
in the agent's sandbox, and `harbor lint` flags that (`shared-verifier`). Tasks use
`environment_mode = "separate"` with no `tests/Dockerfile`, so Harbor starts a *fresh*
container from the same environment image, then re-materialises only the collected
artifact (`/app/src`, `__pycache__` excluded) through its sanitising tar filter. The
agent cannot modify the upstream regression tests, the grader or the installed packages
that the verifier uses.

**What the agent can see.** Only `instruction.md` and the image built from
`environment/`. Harbor uploads `solution/` only for the oracle and `tests/` only to the
verifier container. The image runs the agent as uid 1000 (`agent`), with
`network_mode = "no-network"` enforced by Harbor's egress sidecar. All of this is
measured from inside Harbor's agent container by a probe agent (see AUDIT).

**Manifests are measured, not declared.** `fail_to_pass.json` lists the feature tests
that fail on the baseline and pass with the reference in the task image. A feature test
that passes on the baseline rejects the task. `pass_to_pass.json` lists every upstream
test in the statically selected files that passes both before and after. Selection
matches the AST identifiers of the symbols the patch changes against every upstream test
module, plus the target's invariant tests (`tests/test_imports.py`,
`tests/test_info_dict.py`). Node ids are pytest's own, recorded by a 61-line pytest plugin
(`vf_report.py`) rather than reconstructed from JUnit XML.

**Reward = the official rule, computed in one place.** `tests/test.sh` calls
`tests/grade.py`, which runs pass_to_pass and fail_to_pass separately (each with its own
log and per-test outcome JSON):

| Situation | Reward |
| --- | --- |
| any pass_to_pass test not passing | 0.0 |
| all pass_to_pass pass, k of n fail_to_pass pass | k / n (1.0 when k = n) |
| the candidate's package no longer imports | 0.0 (scored, not excused) |
| pytest unusable, manifests invalid, pytest internal/usage error | **no reward file**, exit 3 → Harbor records no reward |

**Reproducible packages.** Packages contain no timestamps or run ids. `replay.py`
regenerates every package from the recipe, manifests and metadata and compares SHA-256
digests with the committed files, then re-grades baseline and reference in the image, and
optionally repeats the Harbor runs.

## The automated part and the authored part, stated plainly

| Stage | How it is produced |
| --- | --- |
| Baseline acquisition and verification | automated |
| Repository map | automated (AST) |
| Proposals | automated: catalog entries are instantiated only when grounded in the map; maintenance notes are mined from the source; optional LLM proposals |
| Already-implemented / upstream / scope / duplicate / implementability rejections | automated, with evidence per decision |
| Selection of exactly five | automated (score + diversity) |
| Reference implementation, hidden tests, mutants, instruction text | **authored feature recipes** (offline), or **LLM-synthesised** as anchored edits + tests (`--provider anthropic`), both untrusted until proved |
| fail_to_pass / pass_to_pass manifests | automated, measured in the task image |
| Packaging, linting, Harbor runs, mutation testing, variation, reports | automated |

The offline factory has five implementation strategies, written against Click 8.5.1 and
bound to exact source anchors. A recipe that does not bind is never guessed at. No live
LLM run was performed for the committed dataset (no API key was available); the LLM
path is unit-tested with a stubbed transport only.

## Module map

| Module | Responsibility |
| --- | --- |
| `baseline.py` | target config, exact-SHA checkout, verification record |
| `repo_map.py` | static repository map, upstream API identifiers via `git show` |
| `catalog.py` | capability catalog, grounding, proposals |
| `screening.py` | gates, scoring, behavioural similarity, selection |
| `features/` | five feature recipes + `DynamicRecipe` for LLM-synthesised ones |
| `templates.py` | Dockerfile, solve.sh, instruction.md, task.toml renderers |
| `localval.py` | trees, reference.patch, manifest measurement, grading, mutation testing |
| `container.py` | docker client resolution, image build, network-less runs |
| `package.py` | `harbor task init` scaffold + package files |
| `harbor_cli.py` | Harbor version gate, lint, loader, `harbor run`, job parsing |
| `factory.py` | orchestration and evidence |
| `variation_report.py` | artefact-based variation |
| `replay.py` | byte-identical regeneration + re-proof |
| `assets/` | `test.sh`, `grade.py`, `vf_report.py` copied into every package |
| `harbor_agents/veriforge_probe.py` | Harbor agent that measures isolation from inside the sandbox |

---

# Part II — offline challenge engine (reused components)

## The problem this design solves

Generating a plausible coding task is easy. Generating one that is *known to be a real,
solvable, non-trivial task* is the hard part, and it is the only part that matters if the
output is going to be used to train or evaluate anyone — human or model.

Three failure modes kill a naive generator:

1. **The task is already done.** The model invents a requirement the codebase already
   satisfies, so the "challenge" is a no-op.
2. **The reference solution does not work.** The model writes prose that reads like a
   solution. Nobody ran it.
3. **The tests do not discriminate.** They pass whatever the candidate writes, or they
   assert implementation details and reject correct alternative implementations.

Every architectural decision below exists to make one of those three failures impossible
to hide.

---

## Stage design

### 1. Ingestion — `veriforge/ingest.py`

Accepts a local path, a Git URL (shallow clone) or an archive (extracted with a path
traversal check on every member). Walks the tree with a `.gitignore`-aware matcher
supporting directory rules, globs and negation, on top of a hard exclusion list
(`node_modules`, `.venv`, build output, caches) and a secret-pattern list (`.env`,
`*.pem`, `id_rsa*`, `credentials.json`). Binary extensions and files over 400 KB are
skipped and counted, so the run reports what it did *not* read.

It then detects languages by extension-weighted LOC, frameworks from manifests plus a
bounded import scan, dependencies from `requirements.txt` / `package.json`, entrypoints
from conventional filenames, the test framework and its command, and derives a
`conventions` list (for example "domain types live in models.py") that later feeds the
task prose.

The output is a `RepoContext`: a compact, JSON-serialisable description with a SHA-256
content hash over every file path and body. That hash is the reproducibility anchor —
replay verifies against it.

**Decision: never send a whole repository to a model.** The context is built by analysis
and retrieval. Recipes pull the specific files they bind to.

### 2. Analysis — `veriforge/analysis/python_analyzer.py`

Pure `ast` parsing: functions, classes, methods, decorators, docstrings, signatures,
imports and intra-function call edges. Flask and FastAPI route decorators are recognised
and lifted into `Symbol(kind="route")` with method and path, which is what makes the
HTTP surface available to generation.

**Decision: the target repository is never imported or executed during analysis.** Only
the validation engine executes code, and only inside a snapshot.

### 3–5. Generation — `veriforge/recipes/`

A **recipe** is a parameterised task generator with four responsibilities:

```python
bind(ctx)  -> Binding | None      # does this repository have the shape I need?
spec(...)  -> TaskSpec            # the candidate-facing specification
patch(...) -> list[PatchOp]       # the reference implementation
tests(...) -> GeneratedTests      # the independent acceptance suite
```

`bind` is strict. It locates the real modules by role, then calls `anchored()`, which
requires each source anchor to appear **exactly once** in the real file. A recipe whose
anchors are missing or ambiguous returns `None` and is recorded in the run's rejection
table. This is what makes generated patches guaranteed-appliable instead of hopefully
appliable, and it is why an unfamiliar repository produces fewer tasks rather than broken
ones.

Everything a recipe emits is bound to real values discovered by analysis: file paths,
symbol names, route paths, framework constants. A test asserts that every module and
every symbol cited by a spec genuinely exists in the target repository.

The six shipped recipes deliberately span the engineering taxonomy and the repository's
modules:

| Recipe | Category | Difficulty | Primary modules |
| --- | --- | --- | --- |
| `discount_codes` | feature_implementation | medium | pricing, cart, checkout, models, api, db |
| `quantity_validation` | data_validation | easy | cart |
| `inventory_oversell` | bug_fix | medium | inventory |
| `product_pagination` | api_enhancement | medium | catalog, api |
| `checkout_idempotency` | integration | hard | checkout, db, models, api |
| `digital_shipping` | edge_case_handling | medium | pricing, models, cart |

### Patch representation — `veriforge/patching.py`

Patches are ordered, anchored operations (`create`, `replace_once`, `append`) rather than
line-numbered diffs, because anchors survive unrelated edits elsewhere in the file and
fail loudly instead of silently misapplying.

- `dry_run` simulates the whole sequence against a virtual overlay and reports every
  problem without touching disk.
- `apply_patch` refuses to write anything unless the entire sequence is applicable — so a
  patch is all-or-nothing.
- Paths are resolved and checked to stay inside the workspace.
- `render_diff` produces a git-applyable unified diff (with `new file mode` headers) for
  display and for the evaluation runner, computed without mutating anything.

### Test generation

Acceptance suites assert **observable behaviour**: HTTP status codes and response bodies,
returned values, persisted rows, inventory counts. They do not assert that a particular
function or attribute exists, so a candidate is free to implement the requirement
differently. Each suite spans explicit scenario classes — happy path, boundary, invalid
input, side effects, ordering, persistence, regression, determinism — recorded in
`tests_meta.json` and used by the scoring and variation engines.

Several suites carry a deliberate backward-compatibility assertion (for example "the
no-discount price breakdown is byte-identical to today's"), which turns the regression
check into part of the contract rather than an afterthought.

### 6. Validation — `veriforge/validate.py`

The core of the product. For each challenge:

| Step | Snapshot | Runs | Must show |
| --- | --- | --- | --- |
| 0 | baseline | pre-existing suite | the repository starts green |
| 1 | baseline + generated tests | acceptance suite | **≥ 1 case fails** — the behaviour really is absent |
| 2 | reference (patch applied) | pre-existing suite | **no regressions** vs the baseline outcome map |
| 3 | reference + generated tests | acceptance suite | **all cases pass** |
| 4 | reference + generated tests | acceptance suite again | **identical per-test outcomes** |

Snapshots are independent `shutil.copytree` copies in a temporary directory. Every run is
a subprocess with `cwd` set to the snapshot, a timeout, `PYTHONHASHSEED=0`,
`PYTHONDONTWRITEBYTECODE=1`, and provider API keys removed from the environment. Results
are parsed from pytest's JUnit XML, giving a per-test outcome map rather than a scraped
exit code — which is what makes the regression comparison (step 2) and the determinism
comparison (step 4) exact.

Regression detection compares outcome *maps*, not counts: a test that passed on the
baseline and fails on the reference is a regression; a test that was already failing is
not held against the challenge. A baseline-passing test that is **absent** from the
reference run is also a regression — deleting or renaming an inconvenient test must never
be a way to satisfy "no regressions" (this was a real hole, found and fixed during the
release audit; see [audit.md](audit.md) D3).

**Environment failures are a third verdict.** Timeouts, collection errors, a missing
pytest, or a generated suite that requires an unavailable fixture produce
`ENVIRONMENT_ERROR` with a note — never a silent "fail" that would be mistaken for
evidence.

Static safeguards run alongside execution and reject suites that are assertion-free,
vacuous (`assert True`), networked, sleep-based, unseeded-random, or wall-clock dependent.

### 7. Quality scoring — `veriforge/scoring.py`

Eight weighted components, each returning a 0–1 score **and the sentence that explains
it**:

| Component | Weight | Measures |
| --- | --- | --- |
| requirement_completeness | 15% | how many specification sections are substantive |
| repository_relevance | 15% | cited modules/symbols/patch targets that genuinely exist |
| acceptance_criteria_clarity | 15% | count, concreteness, absence of vague wording |
| test_quality | 15% | count, assertion density, scenario breadth, discrimination rate |
| edge_case_coverage | 12% | edge scenario classes and concrete edge signals in the source |
| difficulty_appropriateness | 10% | patch size against the declared difficulty's budget |
| scope_feasibility | 10% | blast radius, line count, absence of new dependencies |
| regression_safety | 8% | changes stay inside the declared modules; regressions re-run |

**The score can never promote a challenge.** `band` is computed from the validation
verdict first: anything other than `VALIDATED` yields `GATED - execution verdict X`
regardless of the number. A test asserts exactly this.

### 8. Variation — `veriforge/variation.py`

Similarity between two challenges is

```
0.5 · Jaccard(stopword-filtered word bigrams of title + statement + requirements + criteria)
+ 0.3 · Jaccard(patch files ∪ relevant modules)
+ 0.2 · (same category)
```

The text term catches rewordings, the file term catches "same code, different story", and
the category term catches taxonomy collapse. Pairs at or above 0.55 are near-duplicates;
`deduplicate` keeps the first of each cluster and records what it dropped. The run also
reports category and difficulty distributions with normalised Shannon entropy, module
coverage and the number of distinct scenario classes.

Tests cover both directions: an identical copy and a *reworded* copy are both caught,
while the six shipped challenges sit far below the threshold.

### 9. Packaging and reproducibility — `veriforge/generate.py`

Each run writes a self-contained directory. The candidate bundle and the reference bundle
are separate subdirectories, and a test asserts the candidate bundle contains no diff and
no test code.

The manifest records the source identity (path, content hash, Git commit, dirty flag),
the generation configuration, the provider descriptor, the prompt/template version, the
Python and pytest versions, the platform, every validation command, and per-task results.

Task IDs are deterministic: `VF-<RECIPE>-<sha256(content_hash + recipe_id)[:8]>`. The
same repository content always produces the same IDs, so artefacts across runs are
comparable.

**Honest reproducibility claim:** LLM prose is stochastic and VeriForge does not pretend
otherwise. What is guaranteed is deterministic *validation and replay*: `veriforge replay`
re-applies a stored patch and re-runs a stored suite against the pinned content hash and
reports whether the archived evidence still holds — including a warning when the hash has
moved.

### Evaluation runner — `veriforge/evaluate.py`

Takes a candidate solution as either a unified diff (applied with `git apply` in a
snapshot) or a complete modified directory, then runs the repository's own suite followed
by the challenge's hidden suite. It reports overall pass/fail, per-test results,
regression status, criteria status, duration and failure diagnostics.

This is what turns the factory into an evaluation platform: the same artefacts that prove
a challenge is real also grade a coding agent's attempt at it. `demo/candidates/` holds
two deliberately partial solutions — each passes most tests and is caught by the specific
edge case it missed.

---

## Dashboard — `web/`

FastAPI over the stored artefacts, plus a vanilla-JS single page (no build step, no
framework, no CDN). It shows the nine pipeline stages live during a run, the repository
intelligence, challenge cards with a baseline-fail/reference-pass evidence bar, a detail
drawer with seven tabs (task, criteria, validation evidence with every command and
per-test outcome, scored quality components, hidden tests, reference diff, provenance),
the variation panel with a similarity heatmap, and the evaluation runner.

Charts follow a validated colour system: a single-hue sequential ramp for the similarity
heatmap, fixed-order categorical hues for distributions, and reserved status colours for
verdicts, each paired with a text label so colour never carries meaning alone.

---

## Security posture

| Risk | Mitigation |
| --- | --- |
| Generated or candidate code runs on the host | Separate temporary snapshots; the original tree is never executed against or written to |
| Runaway execution | Per-suite subprocess timeout, surfaced as `ENVIRONMENT_ERROR` |
| Secret leakage into generated code | Explicit key list **plus** any credential-shaped variable name (`KEY`/`TOKEN`/`SECRET`/`PASSWORD`/`CREDENTIAL`/`AUTH`) removed from every subprocess environment |
| Secrets ingested from the target repository | Secret-pattern files excluded from the walk before they are read |
| Archive path traversal | Absolute names and `..` rejected; **link, hardlink and device members refused outright** (a symlink member plus a file written through it defeats a name-only check); `tarfile` `filter="data"` as a second guard on Python 3.12+ |
| Patch path traversal | Every patch path resolved and checked against the workspace root |
| Shell injection | No shell, no `eval`/`exec`. Every subprocess is an argument list |
| Git URL injection (`ext::sh -c …`, `--upload-pack=…`) | Clone is reachable only through an `https://`/`git@`/`ssh://` scheme allowlist |
| Validating against the wrong interpreter | Suites run under `sys.executable`, not whatever `python3` resolves to on PATH |
| Candidate-file path traversal via the API | Dashboard reduces the name with `Path(...).name` before lookup |

**This is not a sandbox**, and the README says so. For untrusted submissions at scale the
runner belongs in a container or VM; the subprocess boundary is the honest limit of what
this implementation provides.
