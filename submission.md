# VeriForge: hackathon submission

**Innodata AI Hackathon 2026 · Track 1, Coding Task Factory**

**Summary.** VeriForge turns an existing codebase into Harbor coding tasks and keeps only the ones whose quality it can prove by running them.

The full detail is in the [README](readme.md). The evidence is in [`runs/harbor/harbor_20261206T154213Z_57d9ac6c/REPORT.md`](runs/harbor/harbor_20261206T154213Z_57d9ac6c/REPORT.md).

## Problem

It is easy to get a model to write a coding task. It is hard to know whether the task is any good:

- **New:** is the requested feature genuinely missing from the codebase?
- **Solvable:** does a working solution exist?
- **Well tested:** do the tests reject wrong solutions and accept a correct one?
- **Distinct:** is each task different from the others?
- **Reproducible:** can someone else rebuild it and get the same result?

A benchmark made of unverified tasks measures noise.

## Solution

VeriForge is an automated factory. Given an approved repository and commit, here `pallets/click` 8.5.1 at `57d9ac6c2cf793217c7d7b5386281539f17d701c`, it:

1. **Checks the baseline.** It clones the exact commit and verifies the SHA, a clean tree, the origin, the version and the licence. It then runs the upstream test suite inside the task image with the network off.
2. **Maps the repository** statically (AST): modules, public API, type hierarchies and test conventions.
3. **Proposes and screens features.** It makes 19 grounded feature proposals, then rejects any that are already implemented (at the baseline or on upstream `main`), near-duplicates, out of scope, or have no verified implementation. Exactly 5 are selected.
4. **Builds Harbor 0.25 packages** with `harbor task init`. Each has an instruction, a pinned environment, a hidden reference patch, and hidden tests split into `fail_to_pass` (the feature) and `pass_to_pass` (upstream regressions).
5. **Proves each task.** It runs a local container proof, mutation testing, `harbor lint` and Harbor's loader, then `harbor run` with the nop agent (reward 0.0 expected) and the oracle agent (1.0 expected). An isolation probe runs inside Harbor's agent container.
6. **Reports and replays.** It measures variation between the tasks, writes a report, and regenerates every package to confirm it is byte-identical.

## What's new about it

- **Acceptance comes from execution, not judgement.** A task survives only if its tests fail on the original code, pass on the reference, break no upstream test, kill every mutant, and Harbor itself scores nop 0.0 and oracle 1.0. No model is asked whether a task is good.
- **Novelty is checked twice:** against the baseline and against upstream `main`, so no task asks for something that already exists.
- **Tests are checked too.** 43 deliberately wrong implementations were all caught, which shows the tests reject plausible but incorrect code.
- **It is Harbor-native and reproducible.** The packages are standard Harbor 0.25 tasks that pass `harbor lint --select ALL` with 0 findings, and a replay rebuilds all five byte-identically.
- **Isolation is measured, not assumed.** A probe agent confirmed that the agent cannot see `/tests` or `/solution`, runs as a non-root user, and has no HTTP(S) egress.

## Architecture

```
configs/targets/click.json ─► baseline.py (clone + verify) ─► container.py (image + upstream suite)
   ─► repo_map.py (AST map) ─► catalog.py + screening.py (19 proposals → 5)
   ─► features/* recipes (or LLM DynamicRecipe) ─► package.py + templates.py (harbor task init)
   ─► localval.py (container proof + mutation) ─► harbor_cli.py (lint, loader, run nop/oracle/probe)
   ─► variation_report.py + report.py ─► replay.py
```

All of it lives in `veriforge/harbor_factory/`, with a CLI (`python3 -m veriforge harbor …`) and a dashboard at `/harbor`. Design decisions are in [docs/architecture.md](docs/architecture.md); the security and isolation audit is in [docs/audit.md](docs/audit.md).

**Technology stack:** Python 3.11+, the `ast` module, pytest, Docker (via Colima), Harbor 0.25.0 in its own Python 3.12 virtualenv, and a FastAPI/uvicorn dashboard. There is an optional Anthropic API path (`--provider anthropic`) for model-written proposals and implementations.

## Results

| | |
|---|---|
| Upstream Click suite at the baseline (task image, network off) | 2,434 passed, **0 failed** |
| Proposals → selected | 19 → **5**: command aliases, `click.Duration`, `@file` response files, an Examples section in `--help`, mutually exclusive options |
| Hidden tests | 102 `fail_to_pass` · 7,488 `pass_to_pass` |
| Harbor `run -a nop` / `run -a oracle` | **0.0 on 5/5** / **1.0 on 5/5** (10/10 required runs as expected, 0 exceptions) |
| Mutation testing | **43/43** caught (20 semantic mutants + 23 ablations) |
| `harbor lint` (default / `--select ALL`) · Harbor loader | 0 / 0 findings · 5/5 load |
| Replay | 5/5 packages byte-identical, and rewards reproduced |
| Task similarity, mean / max (threshold 0.5) | 0.113 / 0.289, across 5 categories and 3 difficulty levels |
| VeriForge's own test suite | 152 passed |

## What's included

| Deliverable | Where |
|---|---|
| Source code | `veriforge/`, `web/`, `harbor_agents/`, `scripts/`, `Makefile` |
| The 5 Harbor task packages | `datasets/veriforge/` |
| Evidence: Harbor jobs, logs, mutation, lint, replay and report | `runs/harbor/harbor_20261206T154213Z_57d9ac6c/` |
| Documentation | `readme.md`, `docs/` |
| Demo video (2:55, silent) | `submission/walkthrough_silent.mp4` |
| Presentation | `submission/VeriForge_Innodata_2026_Submission.pptx` / `.pdf` |
| Licence | `LICENSE` (MIT) and `third_party_notices.md` |

## Limitations

- **Offline generation.** No API key was available, so the dataset was generated in deterministic offline mode with no live model calls. Discovery, screening and every accept/reject decision are automated. The reference implementations and tests come from five pre-written, anchor-bound recipes, which are proved by execution rather than trusted.
- **Python and Click only.** Zod (TypeScript) and JsonCpp (C++) are not supported.
- **One machine.** Everything was measured on Apple Silicon (arm64), with Docker running through Colima. The base image digest is multi-arch, but amd64 was not executed.
- **DNS resolves inside the sandbox.** This is Harbor's design; HTTP(S) egress is blocked, and that was measured.

## Future scope

- Run the LLM path live, so that model-synthesised implementations go through the same gates, and grow the number of tasks beyond the five recipes.
- Support more languages (TypeScript, C++), using language-specific repository maps and test runners.
- Verify on amd64 and in CI, with periodic replays to catch drift.
- Evaluate real coding agents on the dataset and publish their per-task rewards.
