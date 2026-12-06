# Presentation outline — Innodata AI Hackathon 2026, Track 1

Slide-by-slide content for the official Innodata template. Every number is taken from
`runs/harbor/harbor_20261206T154213Z_57d9ac6c/` (raw evidence) or from `make test`.
Speaker notes are in *italics*.

---

**1 · Title**
VeriForge — an automated factory for Harbor coding tasks, proved by execution.
Track 1: Coding Task Factory · target `pallets/click` 8.5.1 @ `57d9ac6c` · Harbor 0.25.0.

**2 · Problem and motivation**
- Coding benchmarks need tasks that are real, solvable and verifiable.
- Failure modes of naive generation: the feature already exists, the reference solution
  was never run, tests don't discriminate, or the task is a disguised bug fix.
- Hackathon constraint: one repository, one approved commit, Harbor-native packages,
  nop = 0 and oracle = 1.
*Generating a plausible task is easy; proving one is the hard part.*

**3 · The VeriForge solution**
- Reads Click at the approved SHA → discovers missing features → builds Harbor packages.
- Accepts a task only on execution evidence: baseline fails, reference passes, nothing
  regresses, mutants are caught, and Harbor agrees.
- Offline and deterministic: packages regenerate byte-identical.

**4 · Architecture**
Diagram (from `docs/ARCHITECTURE.md` Part I): toolchain gate → exact baseline → task image
and upstream suite → AST repository map → proposals → screening → per-task reference,
tests and manifests → `harbor task init` package → local proof and mutation testing →
`harbor lint` and loader → `harbor run` nop/oracle/probe → reports and replay.
Harbor runs in a separate Python 3.12 venv and is driven only through its CLI.

**5 · Baseline and repository analysis**
- HEAD = `57d9ac6c2cf793217c7d7b5386281539f17d701c`, tree `df31833c…`, clean, origin,
  version 8.5.1, BSD-3-Clause: 5/5 checks.
- Upstream suite inside the task image, network off: 2,434 passed, 0 failed.
- Static AST map (Click never imported): 64 public API names, 81 classes, test
  conventions, docs, changelog, one `XXX` maintenance note.

**6 · Automated feature discovery and selection**
- 19 grounded proposals → 5 selected.
- Rejected: 9 already implemented (checked at the baseline and on upstream `main`
  `08b803c`), 3 near-duplicates (e.g. dependent options vs exclusive options, 0.733),
  1 out of scope (maintenance note), 1 with no verifiable implementation strategy.
- Scoring: feasibility, novelty, relevance, testability, distinctness.
*Every rejection carries evidence in `screening.json`.*

**7 · The five generated tasks**
| Task | Category | Difficulty | fail→pass | pass→pass |
| --- | --- | --- | --- | --- |
| Command aliases | command-groups | hard | 20 | 1,655 |
| Duration parameter type | type-conversion | medium | 38 | 868 |
| Response files (`@args.txt`) | argument-parsing | hard | 16 | 1,655 |
| Help examples section | help-formatting | easy | 11 | 1,655 |
| Mutually exclusive options | parameter-constraints | medium | 17 | 1,655 |
No bug fixes · mean pairwise similarity 0.113, max 0.289 · 5 categories.

**8 · Harbor task package**
`task.toml` (schema 1.4; SHA, tree and license in `[metadata]`; separate verifier;
no-network; non-root agent), `instruction.md`, `environment/Dockerfile` (digest-pinned
Python 3.12, fetch by SHA plus assertion), `solution/solve.sh` + `reference.patch`,
`tests/test.sh` → `grade.py`, `fail_to_pass.json`, `pass_to_pass.json`.
`harbor lint`: 0 findings (default and `--select ALL`); Harbor loader: 5/5.

**9 · NOP vs ORACLE validation**
- 10 Harbor runs: nop **0.0 × 5**, oracle **1.0 × 5**, 0 exceptions (plus 5 isolation-probe runs).
- Example (command aliases): nop `0/20` feature, `1655/1655` regression; oracle `20/20`,
  `1655/1655`.
- Isolation probe inside Harbor's agent container: no `/tests`, no `/solution`, no
  hidden files, user `agent`, HTTP(S) egress blocked — 5/5.

**10 · Mutation testing and reliability**
- 43/43 mutation cases caught (20 semantic mutants + 23 single-edit ablations).
- Partial rewards on realistic incomplete implementations: 0.9, 0.95, 0.45, 0.15.
- Determinism: the reference was graded twice with identical outcomes; replay regenerated
  all 5 packages byte-identical and reproduced Harbor's nop and oracle results.
- VeriForge's own test suite: 152 passed.

**11 · Limitations (stated plainly)**
- Offline generation: **no live AI API call** in the submitted evidence; the LLM path
  (`claude-opus-5-5`, structured JSON) is unit-tested only.
- Reference implementations and tests come from 5 pre-written strategies; discovery,
  selection and every accept/reject decision are automated.
- Click only (no Zod or JsonCpp); executed on Apple Silicon (arm64) only.
- DNS resolution is allowed in the sandbox by Harbor's design; apt packages are not pinned.

**12 · Impact and next steps**
- Every task ships with its own proof: Harbor runs, mutation results, replay.
- Next: live LLM synthesis through the same gates, amd64 runs, Zod and JsonCpp analysers,
  and real agent evaluations on the dataset.
*Close: five tasks, scored 0 untouched and 1 solved — in Harbor, not just on a laptop.*
