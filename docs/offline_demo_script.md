> **Note:** the original demo script for the offline ShopCart engine, kept for reference.
> The competition demo is [DEMO_SCRIPT.md](../DEMO_SCRIPT.md).

# VeriForge — demo script

Everything below runs offline. No API key, no Docker, no build step.

```bash
python3 -m pip install -r requirements.txt
```

---

## The 90-second version

Three commands. Nothing is narrated that the terminal does not print.

```bash
# 1. the input is a real codebase with its own passing suite
cd fixtures/shopcart && python3 -m pytest -q && cd ../..

# 2. the whole factory: generate 6 challenges, prove every one by execution
python3 -m veriforge generate

# 3. the proof, as RAW pytest output: the generated suite fails on the untouched
#    repository, passes on the reference patch, and breaks nothing that worked
python3 scripts/prove_one_challenge.py
```

> *"VeriForge reads a repository, writes engineering tasks grounded in its real symbols,
> writes a working reference implementation and an independent test suite for each — and
> then proves each one by execution. A challenge is only accepted if its tests genuinely
> fail on the original code, genuinely pass on the reference, break none of the 30
> pre-existing tests, and do the same thing twice. Six challenges, six categories, all
> six validated. No model was asked whether any of that was true."*

What step 3 prints, in order: the repository's own 30 tests passing; the generated suite
failing on the untouched code with real assertions (`DID NOT RAISE OutOfStockError`,
`assert 200 == 409`, `assert -3 >= 0`); the reference patch applying; 30 pre-existing
tests still passing; the generated suite now 14/14 green; and a verdict derived purely
from those pytest exit codes.

---

## The 5-minute version

### 0 · One command

```bash
python3 scripts/demo.py
```

Runs the whole pipeline and prints measured evidence: generation, validation, replay, the
reference solution passing the hidden suites, and two deliberately partial candidates
being caught. Takes about a minute.

For the visual version:

```bash
python3 -m uvicorn web.server:app --port 8000   # open http://127.0.0.1:8000
```

The dashboard analyses the demo repository on load and shows the most recent run.

---

## 1 · Show the target codebase is real (30 s)

```bash
cd fixtures/shopcart && python3 -m pytest -q && cd ../..
```

> *"This is the input: an 829-line Flask commerce API — catalog, carts, inventory
> reservations, pricing, checkout, SQLite orders — with 30 of its own passing tests.
> VeriForge has never been told anything about it."*

---

## 2 · Repository intelligence (45 s)

```bash
python3 -m veriforge ingest
python3 -m veriforge recipes
```

> *"Static analysis only — nothing in the target is imported or executed. It finds 10
> modules, 72 symbols, 12 HTTP routes, the framework, the test command, and derives the
> project's conventions. Then it reports which task generators actually bind to this
> repository's shape, and six do."*

On the dashboard this is the **Repository intelligence** panel at the top.

---

## 3 · Generate the challenges (1 min)

```bash
python3 -m veriforge generate
```

Or press **Generate** in the dashboard and watch the nine pipeline stages advance live.

> *"Six challenges across six engineering categories and three difficulty levels. For
> each one it wrote a task specification, a working reference implementation and an
> independent acceptance suite — then it ran all of them."*

Expected output:

```
generated 6, validated 6, rejected 0, test fns 95 (109 cases),
baseline failures 73, regression tests re-run 180
variation: mean similarity 0.0511, 6 categories, 0 near-duplicates
```

---

## 4 · The evidence — this is the whole pitch (1 min 30 s)

Open any challenge card, then the **Validation evidence** tab. Use *Fix oversell:
reservations ignore units already reserved*.

Point at, in order:

1. **The checks table** — eight checks, all green, including *baseline not already
   satisfied* and *no regressions*.
2. **"Tests failing on the unmodified repository (8)"** — named tests.
3. **Suite 1, the untouched baseline** — `8 failed`, with the actual pytest messages:
   `DID NOT RAISE OutOfStockError`, `assert 200 == 409`, `assert -3 >= 0`. *"The oversell
   bug is real and the test reproduces it."*
4. **Suite 2, the reference implementation** — `14 passed`.
5. **Suite 3, the repeat run** — identical outcomes.
6. **Suite 4, the pre-existing suite** — all 30 still passing.
7. **The commands** shown under each suite — *"those are the exact commands; you can run
   them yourself."*

> *"No language model asserted that this task is valid. A test failed on the original
> code, passed on the reference, and nothing that worked before broke. That is the
> difference between a question generator and a challenge factory."*

Then the **Reference patch** and **Hidden tests** tabs:

> *"The reference solution is a real applyable patch, stored separately from what the
> candidate sees. The tests assert observable behaviour — status codes, stock counts,
> persisted rows — never that a particular private method exists."*

---

## 5 · Show the validator can say no (45 s)

This is the credibility slide.

```bash
python3 -m pytest tests/test_validate.py -v
```

> *"We build deliberately broken challenges and assert that each is caught: a task the
> baseline already satisfies, a reference that fails its own tests, a reference that
> regresses existing behaviour, a reference that **deletes** inconvenient passing tests,
> a reference that wipes the suite, a patch that no longer applies, and a vacuous test
> suite. Plus: a pytest timeout is an environment error and never evidence, suites run
> under the same interpreter as VeriForge, and credential-shaped environment variables
> never reach sandboxed code."*

That "deletes inconvenient tests" case was a **real hole** we found auditing ourselves
before submitting — a reference patch that implemented the feature and silently dropped
two of three passing tests used to be marked VALIDATED. It is fixed, and five more
defects are written up in [docs/audit.md](docs/audit.md).

---

## 6 · Meaningful variation (30 s)

The **Variation** panel and similarity heatmap.

> *"Six challenges, six categories, three difficulties, nine repository files. Mean
> pairwise similarity 0.051 against a 0.55 near-duplicate threshold — these are different
> tasks, not one task reworded. The engine blends text similarity, file overlap and
> category identity, and it catches a reworded duplicate: there is a test for that."*

---

## 7 · The factory is also an evaluation platform (1 min)

In the **Evaluation runner** panel, or on the CLI:

```bash
RUN=$(ls -d runs/run_* | tail -1)
TASK=VF-DIGITAL-SHIPPING-f1536549

# the reference solution
python3 -m veriforge evaluate $TASK --diff $RUN/challenges/$TASK/reference/patch.diff

# a plausible but incomplete attempt
python3 -m veriforge evaluate $TASK --diff demo/candidates/digital_shipping_naive.diff
```

The reference passes 16/16. The partial candidate passes 14/16 and is caught by exactly
the edge case it missed:

```
FAILED test_threshold_is_assessed_on_the_physical_subtotal      assert 0 == 599
FAILED test_physical_subtotal_one_cent_below_the_threshold...   assert 0 == 599
```

> *"That candidate waives shipping for digital-only carts — which looks right — but still
> assesses the free-shipping threshold against the whole order value. The hidden suite
> finds it. Point this at a coding agent instead and you have a benchmark built from your
> own codebase."*

---

## 8 · Reproducibility (30 s)

```bash
python3 -m veriforge replay
```

> *"Replay verifies the repository's content hash, re-applies every stored patch and
> re-runs every stored suite. All six reproduce. We don't claim deterministic LLM
> generation — nobody can. We claim deterministic validation and replay of stored
> artefacts, and here it is."*

---

## 9 · Close

```bash
python3 -m pytest tests/         # 109 passing
python3 -m veriforge report      # the full machine-generated validation report
```

> *"Everything you saw is in the committed run directory: candidate bundles, reference
> patches, hidden tests, per-test validation records, quality components and the
> variation report, each pinned to the exact repository commit and content hash. Known
> limitations are in the README and docs/audit.md. The two biggest: isolation is
> process-level, not a security sandbox — we say so rather than calling a subprocess a
> sandbox; and the six recipes are coupled to verbatim source anchors, so an unrelated
> repository yields zero challenges plus a rejection table naming every missing module
> and anchor. We measured that boundary rather than guessing it."*

### If a judge asks "is any of this actually AI?"

Answer precisely, because the code is auditable:

> *"One network call site exists in the whole codebase, in `providers/base.py`, reachable
> only with `--provider anthropic` and an API key. No key was available here, so every
> committed artefact came from the deterministic analyzer-grounded provider and each
> `task.json` records that in its `prose_source` field. With a key, a model rewrites the
> narrative fields only — the reference patch, the tests and the verdict are never a
> model's output. That split is deliberate: a model can improve how a task reads, never
> whether it is valid."*

---

## If something goes wrong

| Symptom | Fix |
| --- | --- |
| `no runs found` | `python3 -m veriforge generate` |
| Port 8000 busy | `python3 -m uvicorn web.server:app --port 8001` |
| `ModuleNotFoundError: flask` | `python3 -m pip install -r requirements.txt` |
| Dashboard shows no challenges | select a run in the sidebar, or press **Generate** |
