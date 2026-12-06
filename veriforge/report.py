"""Markdown validation report generated from measured results only."""

from __future__ import annotations

from pathlib import Path
from typing import Dict


def _tick(value) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "NO"
    return "n/a"


def write_markdown_report(run_dir: Path, manifest: Dict, variation: Dict, results: Dict) -> Path:
    t = manifest["totals"]
    src = manifest["source"]
    lines = [
        f"# VeriForge validation report - `{manifest['run_id']}`",
        "",
        "Every number below was produced by executing the generated artefacts in isolated "
        "snapshots during this run. Nothing here is estimated.",
        "",
        "## Source repository",
        "",
        f"- **Repository**: `{src['name']}` (`{src['requested']}`)",
        f"- **Content hash**: `{src['content_hash']}`",
        f"- **Git commit**: `{src['git_commit'] or 'not a git repository'}`"
        + (" (working tree dirty)" if src.get("git_dirty") else ""),
        f"- **Languages**: " + ", ".join(f"{k} ({v} LOC)" for k, v in
                                         manifest["repository"]["languages"].items()),
        f"- **Frameworks detected**: " + ", ".join(manifest["repository"]["frameworks"]),
        f"- **Modules / symbols / routes analysed**: "
        f"{manifest['repository']['module_count']} / {manifest['repository']['symbol_count']} / "
        f"{manifest['repository']['route_count']}",
        f"- **Pre-existing test command**: `{' '.join(manifest['repository']['test_command'])}`",
        "",
        "## Generation configuration",
        "",
        f"- **Provider**: `{manifest['configuration']['provider']}`",
        f"- **Prompt/template version**: `{manifest['environment']['prompt_template_version']}`",
        f"- **Environment**: Python {manifest['environment']['python']}, "
        f"{manifest['environment']['pytest']}, {manifest['environment']['platform']}",
        f"- **Repeat runs per task**: {manifest['configuration']['repeats']}",
        "",
        "## Totals",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Recipes available | {t['recipes_available']} |",
        f"| Tasks generated | {t['tasks_generated']} |",
        f"| Tasks validated | {t['tasks_validated']} |",
        f"| Tasks rejected | {t['tasks_rejected']} |",
        f"| Acceptance test functions generated | {t['acceptance_test_functions']} |",
        f"| Acceptance test cases executed (after parametrisation) | "
        f"{t['acceptance_test_cases']} |",
        f"| Acceptance tests failing on baseline (confirmed absent behaviour) | "
        f"{t['baseline_failures_confirmed']} |",
        f"| Pre-existing tests re-run against references | {t['regression_tests_rerun']} |",
        f"| Tasks with a matching repeat run | {t['deterministic_repeats_matching']} |",
        f"| Wall-clock duration | {manifest['duration_s']}s |",
        "",
        "## Per-task evidence",
        "",
        "| Task | Category | Diff. | Test fns | Cases | Fail on baseline | Pass on reference | "
        "Regression | Repeat match | Quality | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in manifest["challenges"]:
        lines.append(
            f"| `{item['task_id']}`<br>{item['title']} | {item['category']} | "
            f"{item['difficulty']} | {item['test_count']} | {item['acceptance_total']} | "
            f"{item['baseline_failures']}/{item['acceptance_total']} | "
            f"{item['acceptance_passed']}/{item['acceptance_total']} | "
            f"{item['regression_passed']} passed | {_tick(item['deterministic'])} | "
            f"{item['quality_score']} ({item['quality_band']}) | **{item['verdict']}** |"
        )

    lines += ["", "## Validation checks per task", ""]
    for tid, bundle in results.items():
        v = bundle["validation"]
        if not v:
            continue
        lines.append(f"### `{tid}`")
        lines.append("")
        lines.append("| Check | Result |")
        lines.append("| --- | --- |")
        for name, ok in v.checks.items():
            lines.append(f"| {name.replace('_', ' ')} | {_tick(ok)} |")
        lines.append("")
        if v.failing_on_baseline:
            shown = ", ".join(f"`{n.split('::')[-1]}`" for n in v.failing_on_baseline[:6])
            more = f" (+{len(v.failing_on_baseline) - 6} more)" if len(v.failing_on_baseline) > 6 else ""
            lines.append(f"Failing on the unmodified repository: {shown}{more}")
            lines.append("")
        for reason in v.reasons:
            lines.append(f"- {reason}")
        lines.append("")
        lines.append("Commands executed:")
        lines.append("")
        for cmd in v.commands:
            lines.append(f"    {' '.join(cmd)}")
        lines.append("")

    lines += [
        "## Variation",
        "",
        f"- **Challenges compared**: {variation['challenge_count']} "
        f"({variation['pair_count']} pairs)",
        f"- **Mean pairwise similarity**: {variation['mean_similarity']} "
        f"(max {variation['max_similarity']}, min {variation['min_similarity']})",
        f"- **Near-duplicate threshold**: {variation['near_duplicate_threshold']} - "
        f"{len(variation['near_duplicate_pairs'])} pair(s) above it",
        f"- **Distinct categories**: {variation['distinct_categories']} "
        f"({variation['category_distribution']}), normalised entropy "
        f"{variation['category_entropy']}",
        f"- **Difficulty spread**: {variation['difficulty_distribution']}, normalised entropy "
        f"{variation['difficulty_entropy']}",
        f"- **Repository files touched across the set**: {variation['modules_touched']}",
        f"- **Distinct test scenario classes**: {variation['distinct_scenario_kinds']} "
        f"({', '.join(variation['scenario_kinds'])})",
        f"- **Verdict**: {variation['verdict']}",
        "",
    ]
    if manifest["rejected"]:
        lines += ["## Rejected candidates", "", "| Recipe/Task | Stage | Reason |",
                  "| --- | --- | --- |"]
        for r in manifest["rejected"]:
            detail = r["reason"]
            if r.get("missing_requirements"):
                detail += ": " + "; ".join(r["missing_requirements"][:3])
            lines.append(f"| `{r.get('task_id') or r.get('recipe')}` | {r['stage']} | "
                         f"{detail} |")
        lines.append("")

    lines += [
        "## Known limitations",
        "",
        "- Validation runs each snapshot as a subprocess in an isolated temporary directory with "
        "a timeout and a scrubbed environment. That is process isolation, **not** a security "
        "sandbox; untrusted candidate patches should be evaluated in a container or VM.",
        "- The recipe library is shape-matched against the target repository. A repository "
        "without the anchors a recipe needs yields fewer tasks rather than invalid ones; the "
        "rejected table above reports every such case.",
        "- Reference patches and acceptance tests are synthesised deterministically from static "
        "analysis. With `--provider anthropic` a model may rewrite narrative prose only; any "
        "model-added acceptance criterion is labelled prose-only and is not machine-verified.",
        "- Only Python repositories are analysed at symbol level today; other languages are "
        "ingested and inventoried but have no recipes.",
        "- Expiry-dated fixtures (for example the expired discount code) are evaluated against "
        "the system clock, so those tests assume a current date after 2020.",
        "- LLM generation is stochastic by nature. VeriForge therefore guarantees deterministic "
        "**validation and replay** of stored artefacts, not deterministic regeneration of prose.",
        "",
    ]
    out = run_dir / "REPORT.md"
    out.write_text("\n".join(lines))
    return out
