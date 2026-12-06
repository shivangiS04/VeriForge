# VeriForge: submission deck content and sources

Deck: `submission/VeriForge_Innodata_2026_Submission.pptx` (17 slides, 16:9, 10 × 5.625 in),
built on the official template `Innodata | IDEA SUBMISSION.pptx`. The PDF
`submission/VeriForge_Innodata_2026_Submission.pdf` was exported from that PPTX by
Microsoft PowerPoint.

Evidence run referenced throughout: `runs/harbor/harbor_20261206T154213Z_57d9ac6c/`
(abbreviated below as `RUN/`).

## Template mapping

The template's eleven slides are kept in their original order. Each content slide keeps its
original question as a small blue label above a one-line message title. Six slides were added
as copies of the template's own content slide, so they share the header bar, logos and footer
stripe.

| # | Template slot | Title on slide | Core message |
| --- | --- | --- | --- |
| 1 | Title (Team / Leader / Problem) | VeriForge · Shivangi Singh · Track 1: Coding Task Factory | Target pallets/click 8.5.1, baseline 57d9ac6c, Harbor 0.25.0 |
| 2 | Brief about the idea | Generating a coding task is easy. Proving it is valid is the hard part | Four failure modes of naive generators; VeriForge accepts a task only when execution proves it |
| 3 | Opportunity | Every task ships with its own execution proof | How it differs, how it solves the problem, USP; four headline results |
| 4 | List of features | Six capabilities behind one accept-or-reject pipeline | Ingestion, repository intelligence, screening, Harbor packaging, verification, mutation and replay |
| 5 | *added* | Five genuinely different features, not bug fixes | The five tasks: API, capability, distinct behaviour, feature-test count |
| 6 | Process flow diagram | From one pinned commit to proven Harbor tasks | The 10-stage pipeline with one verified fact per stage |
| 7 | *added* | 19 candidates screened, 5 selected, every rejection evidenced | Verified baseline card plus a 19-segment selection bar |
| 8 | Wireframes / mock diagrams | The evidence is browsable in the VeriForge dashboard | Real screenshots of `/harbor` |
| 9 | Architecture diagram | Harbor task package: the agent sees the task, never the answer | Package tree (agent-facing vs hidden) and the environment → agent → verifier → reward flow |
| 10 | *added* | 10 of 10 Harbor runs returned exactly the expected reward | NOP vs ORACLE matrix, observed rewards, per-task feature and regression counts |
| 11 | *added* | The tests reject wrong code, and the factory reproduces itself | 43/43 mutants, replay, similarity, test-suite counts with their definitions |
| 12 | Technologies | Built on open, reproducible tooling | Factory core, execution, Harbor, product and AI |
| 13 | Estimated implementation cost | Runs on a laptop with zero model-API spend | $0 API, ~28 min run, ~46 s per trial, 85 MB image |
| 14 | Add as per the requirements | Everything a judge needs to re-run and check it | Deliverables and reproduce commands |
| 15 | *added* | What we validated, and what we do not claim | Limitations and transparency |
| 16 | *added* | Proven by execution, not by assertion | Closing statement and practical value |
| 17 | Thank you | (template slide, unchanged) | |

## Sources of every figure

| Figure on the slides | Value | Source (verified while building the deck) |
| --- | --- | --- |
| Repository, version, license | pallets/click, 8.5.1, BSD-3-Clause | `RUN/summary.json` → `target`; `RUN/REPORT.md` |
| Baseline commit | `57d9ac6c2cf793217c7d7b5386281539f17d701c` | `RUN/baseline.json`; every `task.toml` `[metadata]` |
| Verification checks | 5/5 true | `RUN/REPORT.md` (commit, clean tree, origin, version, license) |
| Upstream suite at baseline | 2,434 passed, 0 failed | `RUN/REPORT.md`, `logs/baseline_upstream_suite.log` |
| Harbor version | 0.25.0 | `RUN/toolchain.json`, dashboard header |
| Docker | 29.5.2 (shown as 29.5) | `RUN/REPORT.md` toolchain |
| Repository map | 81 classes, 64 public exports | `RUN/repo_map.json` (`classes`, `public_api`) |
| Proposals and funnel | 19 → 5 selected; 9 novelty, 3 duplicate, 1 scope, 1 implementability | `RUN/summary.json` → `screening_funnel`; `RUN/screening.json` |
| Selection scores | 0.9338–1.0 (shown as 0.93–1.00) | `RUN/REPORT.md` proposal table |
| Near-duplicate example | dependent vs mutually exclusive options, 0.733 | `RUN/REPORT.md` (`P06`) |
| Feature tests per task | 20, 38, 16, 11, 17 (102 total) | `RUN/summary.json` → `fail_to_pass` |
| Regression tests per task | 1,655 ×4, 868 (7,488 summed) | `RUN/summary.json` → `pass_to_pass` |
| Difficulty and categories | 2 hard, 2 medium, 1 easy; 5 categories | `RUN/variation.json`, `RUN/summary.json` |
| Harbor NOP rewards | 0.0 × 5 | `RUN/harbor-jobs/*-nop/*/verifier/reward.txt` (read directly) |
| Harbor ORACLE rewards | 1.0 × 5 | `RUN/harbor-jobs/*-oracle/*/verifier/reward.txt` (read directly) |
| Harbor exceptions | 0 | `RUN/harbor_runs.json`, `RUN/REPORT.md` |
| Isolation probe | no /tests, no /solution, egress blocked, 5/5 | `RUN/REPORT.md` isolation table |
| Harbor lint, loader | 0 findings (default and ALL); 5/5 loaded | `RUN/harbor_static.json` |
| Mutation testing | 20/20 semantic + 23/23 ablations = 43/43 | summed from `RUN/summary.json` → `mutation` |
| Reference graded twice | reference / repeat = 1 / 1 per task | `RUN/summary.json` → `local` |
| Byte-identical replay | 5/5 SHA-256 match; Harbor results reproduced 5/5 | `RUN/replay_harbor.json` (`package_sha256_match`, `reproduced`) |
| Similarity | mean 0.113, max 0.289, threshold 0.5 | `RUN/variation.json` |
| VeriForge test suite | 152 passed | `python3 -m pytest tests/` run on 2026-12-06 while building the deck |
| Factory run time | 1,675.4 s (~28 min) | `RUN/summary.json` → `duration_s` |
| Harbor trial time | 43.09–47.78 s (~46 s) | `RUN/REPORT.md` execution table |
| Image size | 84,960,389 bytes (85 MB) | `RUN/replay_harbor.json` → `image.size_bytes` |
| Generation mode | offline-deterministic, 0 live model calls | `RUN/summary.json` → `generation` |
| Reward rules | regression → 0.0; all → 1.0; k/n partial; env failure → no reward | `datasets/veriforge/*/tests/grade.py` docstring |

### How the counts differ

- **102 feature-test cases**: the `fail_to_pass` entries across the five tasks. Each task has its own.
- **7,488 regression-test cases**: the five `pass_to_pass` manifests added together. They overlap, because they are drawn from the same upstream suite.
- **152**: VeriForge's own test suite (`make test`). This is separate from the tasks.
- **10 Harbor runs**: one NOP and one ORACLE per task. The evidence run also contains five isolation-probe runs (15 in total). The deck reports those separately.

## Assumptions and choices

- Team name "VeriForge" and team leader "Shivangi Singh" were confirmed by the user.
- The screenshots in `docs/screenshots/` show an earlier fixture (`shopcart`, which includes bug-fix tasks) and a local path, so the deck does not use them. Slide 8 uses fresh crops of the running dashboard's `/harbor` page for the submitted run instead, captured with headless Chrome. No local paths are visible in the crops.
- The 10/10 claim covers NOP and ORACLE only. Isolation-probe runs are mentioned separately.
- "Expected" and "observed" rewards are kept apart on slide 10. The observed values come from Harbor's own `reward.txt` files.
- Slide 13 reports measured cost, not a projection. Live LLM cost is not estimated because it was never exercised.
