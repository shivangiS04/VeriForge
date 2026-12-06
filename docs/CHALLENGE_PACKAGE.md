# Challenge package format

Every generated challenge is a self-contained directory. The format is documented here so
it can be mapped onto an external task schema or submission interface — no organiser
schema was supplied with this project (see [AUDIT.md](AUDIT.md) §5), so VeriForge defines
its own and keeps it explicit rather than implicit.

```
runs/<run_id>/challenges/<TASK-ID>/
├── candidate/              given to the candidate or coding agent
│   ├── TASK.md             human-readable specification
│   └── task.json           the same, machine-readable (schema below)
├── reference/              withheld from the candidate
│   ├── patch.json          anchored patch operations (replayable)
│   ├── patch.diff          the same change as a git-applyable unified diff
│   ├── tests/<name>.py     the hidden acceptance suite
│   └── tests_meta.json     install path, test names, scenario classes
├── validation.json         every suite run, per-test outcome, command, check
├── quality.json            8 scored components with reasons and weights
└── provenance.json         repository version, provider, template version, timestamps
```

A test asserts the `candidate/` directory contains **only** `TASK.md` and `task.json`, and
that neither contains `diff --git` or `def test_` — the reference solution and hidden
tests cannot leak into what a candidate sees.

## `candidate/task.json`

| Field | Type | Meaning |
| --- | --- | --- |
| `task_id` | string | Deterministic: `VF-<RECIPE>-<sha256(content_hash+recipe)[:8]>` |
| `title` | string | One-line summary |
| `category` | string | One of the eight engineering categories in `veriforge/models.py` |
| `difficulty` | string | `easy` \| `medium` \| `hard` |
| `problem_statement` | string | What is wrong or missing, grounded in real files |
| `business_context` | string | Why it matters |
| `existing_behavior` | string | What the pinned repository does today |
| `expected_behavior` | string | What it must do after the change |
| `functional_requirements` | string[] | Behavioural requirements |
| `non_functional_requirements` | string[] | Constraints on how, not what |
| `acceptance_criteria` | string[] | Concretely checkable statements |
| `constraints` | string[] | Blast radius and out-of-scope notes |
| `relevant_modules` | string[] | Repository-relative paths |
| `grounded_symbols` | string[] | `path::Symbol` references verified to exist |
| `estimated_scope` | string | Rough size of the expected change |
| `technical_assumptions` | string[] | Assumptions a solver may rely on |
| `test_expectations` | string[] | What the hidden suite will exercise |
| `prose_source` | string | Which provider wrote the narrative fields |
| `source_repository` | string | Name of the target repository |
| `source_git_commit` | string \| null | **Starting repository version** |
| `source_content_hash` | string | SHA-256 over every ingested file path and body |

The last three pin the **exact starting repository version** in the candidate-facing
package, so a challenge can be re-targeted and replayed without consulting the run
manifest. `TASK.md` shows the same values in its header table.

## `reference/patch.json`

An ordered list of anchored operations, applied all-or-nothing:

```json
[{"op": "replace_once", "path": "shopcart/inventory.py", "old": "...", "new": "..."},
 {"op": "create",       "path": "shopcart/discounts.py", "content": "..."},
 {"op": "append",       "path": "shopcart/models.py",    "new": "..."}]
```

`replace_once` requires its anchor to occur **exactly once**; anything else aborts the
whole patch. `patch.diff` is the identical change rendered as a unified diff (with
`new file mode` headers) and is what the evaluation runner applies with `git apply`.

## `validation.json`

Carries `verdict` (`VALIDATED` | `REJECTED` | `ENVIRONMENT_ERROR`), the named `checks`,
human-readable `reasons`, `failing_on_baseline`, `deterministic`, the executed `commands`,
and a full `SuiteResult` for each of the five runs: baseline suite, baseline acceptance,
reference regression, reference acceptance, and the repeat. Each `SuiteResult` holds
per-test `outcomes` with status, duration and failure message.

## Consuming a package

```bash
# what a candidate is given
cat runs/<run>/challenges/<TASK-ID>/candidate/TASK.md

# grade a solution against the hidden suite
python3 -m veriforge evaluate <TASK-ID> --diff candidate.diff
python3 -m veriforge evaluate <TASK-ID> --solution-dir /path/to/modified/repo

# re-prove the stored evidence against the pinned repository version
python3 -m veriforge replay --task <TASK-ID>
```

The evaluation runner returns overall `PASS`/`FAIL`/`ENVIRONMENT_ERROR`, per-test results,
regression status, criteria status, duration and failure diagnostics as JSON — suitable
for a harness grading coding agents in bulk.
