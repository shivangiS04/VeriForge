"""Markdown report for one Harbor factory run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.4g}"
    return str(v)


def write_run_report(rdir: Path, summary: Dict, baseline: Dict, screening: Dict,
                     harbor: Dict, variation: Dict) -> Path:
    t = summary["totals"]
    tgt = summary["target"]
    toolchain = json.loads((rdir / "toolchain.json").read_text())
    suite = json.loads((rdir / "baseline_suite.json").read_text())
    static = json.loads((rdir / "harbor_static.json").read_text())
    L = []
    w = L.append
    w(f"# VeriForge Harbor factory run `{summary['run_id']}`\n")
    w(f"Generated {summary['created_at']} in {summary['duration_s']} s. Every number below is "
      "read from evidence files in this directory; nothing is estimated.\n")
    w("## Target and baseline\n")
    w("| Field | Value |\n| --- | --- |")
    w(f"| Repository | [{tgt['repository']}]({tgt['repository_url']}) |")
    w(f"| Version | {tgt['version']} |")
    w(f"| Approved base commit | `{tgt['base_commit']}` |")
    w(f"| Verified HEAD | `{baseline['commit']}` |")
    w(f"| Git tree | `{baseline['tree']}` |")
    w(f"| License | {tgt['license']} |")
    w(f"| Source content hash | `{baseline['content_hash']}` |")
    w(f"| Upstream ref compared for novelty | `{baseline.get('upstream_ref_commit')}` |")
    w(f"| Checks | {', '.join(f'{k}={v}' for k, v in baseline['checks'].items())} |\n")
    oc = suite["outcomes"]
    w(f"Upstream suite at the baseline, inside the task image with networking disabled: "
      f"**{oc.get('passed', 0)} passed**, {oc.get('skipped', 0)} skipped, "
      f"{oc.get('xfailed', 0)} xfailed, {oc.get('failed', 0)} failed, "
      f"{oc.get('error', 0)} errors (`logs/baseline_upstream_suite.log`).\n")
    w("## Toolchain\n")
    hv = toolchain["harbor"]
    w(f"- Harbor **{hv['harbor_version']}** ({hv['harbor_python']}, separate virtualenv; "
      f"required {hv['required']})")
    w(f"- Docker server {toolchain['docker_server']}")
    w(f"- Generation: {summary['generation'].get('provider')} "
      f"(mode `{summary['generation'].get('mode')}`, live model calls: "
      f"{summary['generation'].get('live_model_calls')})\n")

    w("## Proposal screening\n")
    w(f"{screening['proposals']} grounded proposals; funnel: "
      + ", ".join(f"{k} {v}" for k, v in screening["funnel"].items()) + ".\n")
    w("| Proposal | Decision | Stage | Score | Reason |\n| --- | --- | --- | --- | --- |")
    for d in screening["decisions"]:
        w(f"| `{d.proposal_id}` | {d.status} | {d.stage} | {_fmt(d.score)} | "
          f"{d.reason.replace('|', '/')} |")
    w("")

    w("## Tasks\n")
    w("| Task | Category | Difficulty | fail→pass | pass→pass | Local baseline / reference / repeat "
      "| Semantic mutants killed | Ablations killed | Harbor nop | Harbor oracle |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for task in summary["tasks"]:
        if task["status"] != "BUILT":
            w(f"| `{task['task_id']}` | REJECTED: {'; '.join(task.get('problems', []))} |"
              + " |" * 8)
            continue
        loc = task["local"]
        mut = task.get("mutation") or {}
        sem = mut.get("semantic") or {}
        abl = mut.get("ablation") or {}
        h = harbor.get(task["task_id"], {})
        w(f"| `{task['task_id']}` | {task['category']} | {task['difficulty']} | "
          f"{task['fail_to_pass']} | {task['pass_to_pass']} | "
          f"{_fmt(loc['baseline_reward'])} / {_fmt(loc['reference_reward'])} / "
          f"{_fmt(loc['reference_repeat_reward'])} | {sem.get('killed', '—')}/{sem.get('total', '—')} | "
          f"{abl.get('killed', '—')}/{abl.get('total', '—')} | "
          f"{_fmt(h.get('nop', {}).get('reward'))} | {_fmt(h.get('oracle', {}).get('reward'))} |")
    w("")
    w("*Local* columns are VeriForge's own container proof (task image, network off, source "
      "mounted read-only, graded by the task's `tests/test.sh`). *Harbor* columns are "
      "rewards recorded by Harbor itself from `harbor run`; the two are reported separately "
      "and never substituted for each other.\n")

    w("## Harbor static validation\n")
    ld, la = static["lint_default"], static["lint_select_all"]
    w(f"- `harbor lint` (default rules): exit {ld['exit_code']}, "
      f"{len(ld['findings'] or [])} findings")
    w(f"- `harbor lint --select ALL`: exit {la['exit_code']}, {len(la['findings'] or [])} findings")
    w(f"- Harbor `Task()` loader (TaskConfig + TaskPaths): "
      f"{sum(1 for e in static['task_loader'] if e['ok'])}/{len(static['task_loader'])} loaded\n")

    if harbor:
        w("## Harbor execution\n")
        w("| Task | Agent | Command | Reward | fail→pass | pass→pass | Exception | Duration |")
        w("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for task_id, runs in harbor.items():
            for label, r in runs.items():
                v = r.get("verifier") or {}
                f2p = v.get("fail_to_pass") or {}
                p2p = v.get("pass_to_pass") or {}
                w(f"| `{task_id}` | {label} | `{r['command']}` | {_fmt(r['reward'])} | "
                  f"{_fmt(f2p.get('passed'))}/{_fmt(f2p.get('expected'))} | "
                  f"{_fmt(p2p.get('passed'))}/{_fmt(p2p.get('expected'))} | "
                  f"{_fmt(r.get('exception'))} | {r['duration_s']} s |")
        w("")
        probes = {k: v.get("isolation-probe", {}).get("isolation_probe")
                  for k, v in harbor.items() if v.get("isolation-probe")}
        if probes:
            w("### Isolation probe (inside Harbor's agent container)\n")
            w("| Task | /tests | /solution | hidden files found | user | egress observed | "
              "HEAD at baseline | tree clean |")
            w("| --- | --- | --- | --- | --- | --- | --- | --- |")
            for task_id, p in probes.items():
                if not p:
                    w(f"| `{task_id}` | probe report missing |" + " |" * 6)
                    continue
                w(f"| `{task_id}` | {p.get('tests_dir_exists')} | {p.get('solution_dir_exists')} | "
                  f"{len(p.get('hidden_files_found', []))} | {p.get('user')} (uid {p.get('uid')}) | "
                  f"{p.get('network_egress_observed')} | "
                  f"{p.get('git_head') == tgt['base_commit']} | {p.get('git_status_porcelain') == ''} |")
            w("")

    w("## Variation\n")
    w(f"Mean pairwise similarity {variation['mean_similarity']} (max {variation['max_similarity']}, "
      f"near-duplicate threshold {variation['near_duplicate_threshold']}); "
      f"{variation['distinct_categories']} categories; difficulty "
      f"{variation['difficulty_distribution']}.\n")
    w("| A | B | changed symbols | test API usage | acceptance text | interactions | category | combined |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for p in variation["pairs"]:
        w(f"| `{p['a']}` | `{p['b']}` | {p['changed_symbols']} | {p['test_api_usage']} | "
          f"{p['acceptance_text']} | {p['interaction_kinds']} | {p['category']} | **{p['combined']}** |")
    w("")
    w("## Totals\n")
    w("```json\n" + json.dumps(t, indent=2) + "\n```\n")
    path = rdir / "REPORT.md"
    path.write_text("\n".join(L))
    return path
