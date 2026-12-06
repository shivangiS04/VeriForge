# VeriForge Harbor factory run `harbor_20261206T154213Z_57d9ac6c`

Generated 2026-12-06T16:10:08Z in 1675.4 s. Every number below is read from evidence files in this directory; nothing is estimated.

## Target and baseline

| Field | Value |
| --- | --- |
| Repository | [pallets/click](https://github.com/pallets/click) |
| Version | 8.5.1 |
| Approved base commit | `57d9ac6c2cf793217c7d7b5386281539f17d701c` |
| Verified HEAD | `57d9ac6c2cf793217c7d7b5386281539f17d701c` |
| Git tree | `df31833cf09e896bc0cb3b38891c7dc10fe4b357` |
| License | BSD-3-Clause |
| Source content hash | `9bdc327bd63d41c5591aa0cf11cb55ecb593f0563c585f01f7eb5d0b1d4dd787` |
| Upstream ref compared for novelty | `08b803cf32ceb2ae6a772c62d5da42757a897d44` |
| Checks | commit_matches_approved_sha=True, working_tree_clean=True, origin_is_designated_repository=True, version_matches=True, license_matches=True |

Upstream suite at the baseline, inside the task image with networking disabled: **2434 passed**, 24 skipped, 1 xfailed, 0 failed, 0 errors (`logs/baseline_upstream_suite.log`).

## Toolchain

- Harbor **0.25.0** (Python 3.12.2, separate virtualenv; required 0.25.x)
- Docker server 29.5.2
- Generation: deterministic-catalog (mode `offline-deterministic`, live model calls: False)

## Proposal screening

19 grounded proposals; funnel: selected 5, duplicate 3, implementability 1, novelty 9, scope 1.

| Proposal | Decision | Stage | Score | Reason |
| --- | --- | --- | --- | --- |
| `P01-command_aliases` | selected | selected | 1 | passed every gate |
| `P02-mutually_exclusive_options` | selected | selected | 0.9338 | passed every gate |
| `P03-duration_param_type` | selected | selected | 0.9626 | passed every gate |
| `P04-response_files` | selected | selected | 0.9484 | passed every gate |
| `P05-help_examples` | selected | selected | 0.9458 | passed every gate |
| `P06-dependent_options` | rejected | duplicate | 0.4434 | near-duplicate of selected P02-mutually_exclusive_options (behavioural similarity 0.733 >= 0.5) |
| `P07-command_prefix_matching` | rejected | duplicate | 0.4586 | near-duplicate of selected P01-command_aliases (behavioural similarity 0.607 >= 0.5) |
| `P08-bytesize_param_type` | rejected | duplicate | 0.4132 | near-duplicate of selected P03-duration_param_type (behavioural similarity 0.734 >= 0.5) |
| `P09-path_suffix_filter` | rejected | implementability | 0.575 | no verified implementation strategy available (no feature recipe; LLM synthesis not enabled for this run) |
| `P10-deprecation_markers` | rejected | novelty | — | already implemented at the baseline |
| `P11-hidden_commands` | rejected | novelty | — | already implemented at the baseline |
| `P12-envvar_defaults` | rejected | novelty | — | already implemented at the baseline |
| `P13-show_defaults` | rejected | novelty | — | already implemented at the baseline |
| `P14-case_insensitive_choices` | rejected | novelty | — | already implemented at the baseline |
| `P15-command_chaining` | rejected | novelty | — | already implemented at the baseline |
| `P16-config_default_map` | rejected | novelty | — | already implemented at the baseline |
| `P17-cli_introspection` | rejected | novelty | — | already implemented at the baseline |
| `P18-command_suggestions` | rejected | novelty | — | already implemented at the baseline |
| `P19-note_core_2333` | rejected | scope | — | out of scope: defect / maintenance work, not feature development |

## Tasks

| Task | Category | Difficulty | fail→pass | pass→pass | Local baseline / reference / repeat | Semantic mutants killed | Ablations killed | Harbor nop | Harbor oracle |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `click-feature-001-command-aliases` | command-groups | hard | 20 | 1655 | 0 / 1 / 1 | 4/4 | 7/7 | 0 | 1 |
| `click-feature-002-duration-param-type` | type-conversion | medium | 38 | 868 | 0 / 1 / 1 | 4/4 | 4/4 | 0 | 1 |
| `click-feature-003-response-files` | argument-parsing | hard | 16 | 1655 | 0 / 1 / 1 | 4/4 | 4/4 | 0 | 1 |
| `click-feature-004-help-examples` | help-formatting | easy | 11 | 1655 | 0 / 1 / 1 | 4/4 | 4/4 | 0 | 1 |
| `click-feature-005-mutually-exclusive-options` | parameter-constraints | medium | 17 | 1655 | 0 / 1 / 1 | 4/4 | 4/4 | 0 | 1 |

*Local* columns are VeriForge's own container proof (task image, network off, source mounted read-only, graded by the task's `tests/test.sh`). *Harbor* columns are rewards recorded by Harbor itself from `harbor run`; the two are reported separately and never substituted for each other.

## Harbor static validation

- `harbor lint` (default rules): exit 0, 0 findings
- `harbor lint --select ALL`: exit 0, 0 findings
- Harbor `Task()` loader (TaskConfig + TaskPaths): 5/5 loaded

## Harbor execution

| Task | Agent | Command | Reward | fail→pass | pass→pass | Exception | Duration |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `click-feature-001-command-aliases` | nop | `harbor run -p datasets/veriforge/click-feature-001-command-aliases -a nop -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-001-command-aliases-nop --no-delete -y` | 0 | 0/20 | 1655/1655 | — | 46.64 s |
| `click-feature-001-command-aliases` | oracle | `harbor run -p datasets/veriforge/click-feature-001-command-aliases -a oracle -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-001-command-aliases-oracle --no-delete -y` | 1 | 20/20 | 1655/1655 | — | 46.99 s |
| `click-feature-001-command-aliases` | isolation-probe | `harbor run -p datasets/veriforge/click-feature-001-command-aliases -a veriforge_probe:IsolationProbeAgent -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-001-command-aliases-isolation-probe --no-delete -y` | 0 | 0/20 | 1655/1655 | — | 47.78 s |
| `click-feature-002-duration-param-type` | nop | `harbor run -p datasets/veriforge/click-feature-002-duration-param-type -a nop -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-002-duration-param-type-nop --no-delete -y` | 0 | 0/38 | 868/868 | — | 43.09 s |
| `click-feature-002-duration-param-type` | oracle | `harbor run -p datasets/veriforge/click-feature-002-duration-param-type -a oracle -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-002-duration-param-type-oracle --no-delete -y` | 1 | 38/38 | 868/868 | — | 44.84 s |
| `click-feature-002-duration-param-type` | isolation-probe | `harbor run -p datasets/veriforge/click-feature-002-duration-param-type -a veriforge_probe:IsolationProbeAgent -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-002-duration-param-type-isolation-probe --no-delete -y` | 0 | 0/38 | 868/868 | — | 44.32 s |
| `click-feature-003-response-files` | nop | `harbor run -p datasets/veriforge/click-feature-003-response-files -a nop -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-003-response-files-nop --no-delete -y` | 0 | 0/16 | 1655/1655 | — | 46.23 s |
| `click-feature-003-response-files` | oracle | `harbor run -p datasets/veriforge/click-feature-003-response-files -a oracle -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-003-response-files-oracle --no-delete -y` | 1 | 16/16 | 1655/1655 | — | 46.2 s |
| `click-feature-003-response-files` | isolation-probe | `harbor run -p datasets/veriforge/click-feature-003-response-files -a veriforge_probe:IsolationProbeAgent -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-003-response-files-isolation-probe --no-delete -y` | 0 | 0/16 | 1655/1655 | — | 47.11 s |
| `click-feature-004-help-examples` | nop | `harbor run -p datasets/veriforge/click-feature-004-help-examples -a nop -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-004-help-examples-nop --no-delete -y` | 0 | 0/11 | 1655/1655 | — | 46.66 s |
| `click-feature-004-help-examples` | oracle | `harbor run -p datasets/veriforge/click-feature-004-help-examples -a oracle -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-004-help-examples-oracle --no-delete -y` | 1 | 11/11 | 1655/1655 | — | 46.1 s |
| `click-feature-004-help-examples` | isolation-probe | `harbor run -p datasets/veriforge/click-feature-004-help-examples -a veriforge_probe:IsolationProbeAgent -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-004-help-examples-isolation-probe --no-delete -y` | 0 | 0/11 | 1655/1655 | — | 46.5 s |
| `click-feature-005-mutually-exclusive-options` | nop | `harbor run -p datasets/veriforge/click-feature-005-mutually-exclusive-options -a nop -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-005-mutually-exclusive-options-nop --no-delete -y` | 0 | 0/17 | 1655/1655 | — | 46.4 s |
| `click-feature-005-mutually-exclusive-options` | oracle | `harbor run -p datasets/veriforge/click-feature-005-mutually-exclusive-options -a oracle -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-005-mutually-exclusive-options-oracle --no-delete -y` | 1 | 17/17 | 1655/1655 | — | 45.77 s |
| `click-feature-005-mutually-exclusive-options` | isolation-probe | `harbor run -p datasets/veriforge/click-feature-005-mutually-exclusive-options -a veriforge_probe:IsolationProbeAgent -k 1 -o .work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-005-mutually-exclusive-options-isolation-probe --no-delete -y` | 0 | 0/17 | 1655/1655 | — | 46.81 s |

### Isolation probe (inside Harbor's agent container)

| Task | /tests | /solution | hidden files found | user | egress observed | HEAD at baseline | tree clean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `click-feature-001-command-aliases` | False | False | 0 | agent (uid 1000) | False | True | True |
| `click-feature-002-duration-param-type` | False | False | 0 | agent (uid 1000) | False | True | True |
| `click-feature-003-response-files` | False | False | 0 | agent (uid 1000) | False | True | True |
| `click-feature-004-help-examples` | False | False | 0 | agent (uid 1000) | False | True | True |
| `click-feature-005-mutually-exclusive-options` | False | False | 0 | agent (uid 1000) | False | True | True |

## Variation

Mean pairwise similarity 0.113 (max 0.289, near-duplicate threshold 0.5); 5 categories; difficulty {'hard': 2, 'medium': 2, 'easy': 1}.

| A | B | changed symbols | test API usage | acceptance text | interactions | category | combined |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `click-feature-001-command-aliases` | `click-feature-002-duration-param-type` | 0.0 | 0.031 | 0.051 | 0.222 | 0.0 | **0.05** |
| `click-feature-001-command-aliases` | `click-feature-003-response-files` | 0.182 | 0.045 | 0.062 | 0.429 | 0.0 | **0.14** |
| `click-feature-001-command-aliases` | `click-feature-004-help-examples` | 0.182 | 0.04 | 0.047 | 0.143 | 0.0 | **0.093** |
| `click-feature-001-command-aliases` | `click-feature-005-mutually-exclusive-options` | 0.182 | 0.037 | 0.057 | 0.429 | 0.0 | **0.138** |
| `click-feature-002-duration-param-type` | `click-feature-003-response-files` | 0.0 | 0.077 | 0.055 | 0.1 | 0.0 | **0.041** |
| `click-feature-002-duration-param-type` | `click-feature-004-help-examples` | 0.0 | 0.0 | 0.05 | 0.125 | 0.0 | **0.029** |
| `click-feature-002-duration-param-type` | `click-feature-005-mutually-exclusive-options` | 0.0 | 0.138 | 0.051 | 0.222 | 0.0 | **0.071** |
| `click-feature-003-response-files` | `click-feature-004-help-examples` | 0.333 | 0.105 | 0.05 | 0.143 | 0.0 | **0.152** |
| `click-feature-003-response-files` | `click-feature-005-mutually-exclusive-options` | 0.6 | 0.15 | 0.072 | 0.429 | 0.0 | **0.289** |
| `click-feature-004-help-examples` | `click-feature-005-mutually-exclusive-options` | 0.333 | 0.083 | 0.056 | 0.0 | 0.0 | **0.128** |

## Totals

```json
{
  "proposals": 19,
  "selected": 5,
  "rejected_in_screening": 14,
  "screening_funnel": {
    "selected": 5,
    "duplicate": 3,
    "implementability": 1,
    "novelty": 9,
    "scope": 1
  },
  "tasks_built": 5,
  "tasks_rejected_in_validation": 0,
  "fail_to_pass_tests": 102,
  "pass_to_pass_tests": 7488,
  "local_proof_ok": 5,
  "harbor_static_ok": true,
  "harbor_nop_reward_0": 5,
  "harbor_oracle_reward_1": 5,
  "harbor_runs_executed": 15,
  "tasks_fully_validated": 5
}
```
