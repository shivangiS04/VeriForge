"""Proposal screening, scoring and diverse selection.

Gates, in order, each recording the evidence behind its decision:

1. grounding    every integration point resolves in the AST repository map
2. scope        features only: defects, bug-fix language, network or credential needs
                are rejected
3. novelty      none of the capability's API identifiers exist at the baseline (AST) or
                on the upstream branch (AST of ``git show <ref>:<file>``)
4. selection    proposals are ranked by score; walking the ranking, a proposal whose
                behavioural similarity to an already selected one reaches the threshold is
                rejected as a near-duplicate, and one without an implementation strategy
                that binds to the baseline source is rejected as not verifiably
                implementable; selection stops at exactly ``count`` tasks.

Scores are transparent sums of named components (feasibility, novelty, relevance,
testability, distinctness), each in [0, 1].
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set

from ..variation import _jaccard, _normalize, _shingles
from .catalog import Proposal
from .repo_map import RepoMap, text_mentions

BUGFIX_RE = re.compile(r"\b(fix(es|ed)?|bug|incorrect|broken|regression|crash(es)?|repair|"
                       r"vulnerab\w*|exploit|cve-\d+)\b", re.IGNORECASE)
SIMILARITY_THRESHOLD = 0.5
WEIGHTS = {"feasibility": 0.25, "novelty": 0.20, "relevance": 0.15, "testability": 0.20,
           "distinctness": 0.20}


@dataclass
class Decision:
    proposal_id: str
    capability_id: str
    title: str
    status: str                        # selected | rejected
    stage: str                         # grounding | scope | novelty | duplicate | implementability | rank | selected
    reason: str
    evidence: Dict = field(default_factory=dict)
    score: Optional[float] = None
    components: Dict[str, float] = field(default_factory=dict)
    rank: Optional[int] = None


def behavioural_similarity(a: Proposal, b: Proposal) -> Dict:
    ea, eb = a.entry, b.entry
    points = _jaccard(set(ea.integration_points), set(eb.integration_points))
    same_class = 1.0 if ea.behaviour_class == eb.behaviour_class else 0.0
    same_cat = 1.0 if ea.category == eb.category else 0.0
    inter = _jaccard(set(ea.interaction_kinds), set(eb.interaction_kinds))
    text = _jaccard(_shingles(_normalize(ea.capability + " " + ea.observable)),
                    _shingles(_normalize(eb.capability + " " + eb.observable)))
    combined = 0.35 * points + 0.25 * same_class + 0.15 * same_cat + 0.15 * inter + 0.10 * text
    return {"integration_overlap": round(points, 3), "same_behaviour_class": bool(same_class),
            "same_category": bool(same_cat), "interaction_overlap": round(inter, 3),
            "text_similarity": round(text, 3), "combined": round(combined, 3)}


def screen(
    proposals: List[Proposal],
    repo: RepoMap,
    *,
    count: int,
    upstream_identifiers: Optional[Set[str]],
    upstream_ref: Optional[str],
    implementation_check: Callable[[Proposal], Dict],
) -> Dict:
    """Run every gate and select exactly ``count`` proposals (or report why not)."""
    api = repo.api_identifiers()
    decisions: Dict[str, Decision] = {}
    survivors: List[Proposal] = []

    for p in proposals:
        e = p.entry
        d = Decision(p.proposal_id, e.capability_id, e.title, "rejected", "", "")
        decisions[p.proposal_id] = d
        if p.missing_points:
            d.stage, d.reason = "grounding", "integration points not found in the source"
            d.evidence = {"missing": p.missing_points}
            continue
        scope_text = " ".join([e.title, e.capability])
        if e.kind != "feature" or BUGFIX_RE.search(scope_text):
            d.stage = "scope"
            d.reason = ("out of scope: defect / maintenance work, not feature development"
                        if e.kind != "feature" else
                        f"out of scope: bug-fix language ({BUGFIX_RE.search(scope_text).group(0)!r})")
            d.evidence = {"kind": e.kind, "text": scope_text[:200]}
            continue
        if e.requires_network or e.requires_credentials:
            d.stage, d.reason = "scope", "requires network access or credentials at test time"
            continue
        found = {probe: api[probe][:3] for probe in e.probes if probe in api}
        docs = text_mentions(repo.root, e.doc_phrases) if e.doc_phrases else {}
        p.evidence = {"baseline_api_hits": found, "doc_mentions": docs}
        if found:
            d.stage = "novelty"
            d.reason = "already implemented at the baseline"
            d.evidence = {"api_identifiers_found": found}
            continue
        if upstream_identifiers is not None:
            upstream_hits = sorted(set(e.probes) & upstream_identifiers)
            p.evidence["upstream_ref"] = upstream_ref
            p.evidence["upstream_api_hits"] = upstream_hits
            if upstream_hits:
                d.stage = "novelty"
                d.reason = f"implemented upstream after the baseline ({upstream_ref})"
                d.evidence = {"upstream_identifiers_found": upstream_hits}
                continue
        survivors.append(p)

    # ---- scoring --------------------------------------------------------------
    impl: Dict[str, Dict] = {p.proposal_id: implementation_check(p) for p in survivors}
    exported_classes = {f"click.{m}.{name}" for name, m in repo.public_api.items()}

    def base_components(p: Proposal) -> Dict[str, float]:
        info = impl[p.proposal_id]
        feas = 0.0
        if info.get("binds"):
            added = info.get("lines_added", 0)
            feas = 1.0 if 25 <= added <= 400 else 0.7
        relevance = 0.6
        if any(".".join(pt.split(".")[:3]) in exported_classes for pt in p.entry.integration_points):
            relevance += 0.2
        if p.evidence.get("doc_mentions"):
            relevance += 0.2
        tests = info.get("tests", 0)
        testability = (0.5 * min(1.0, tests / 10) + 0.3 * min(1.0, info.get("mutants", 0) / 4)
                       + 0.2 * min(1.0, len(p.entry.interaction_kinds) / 4))
        return {"feasibility": round(feas, 3), "novelty": 1.0, "relevance": round(relevance, 3),
                "testability": round(testability, 3)}

    comps = {p.proposal_id: base_components(p) for p in survivors}
    selected: List[Proposal] = []
    remaining = list(survivors)
    rank = 0
    while remaining:
        def total(p: Proposal) -> float:
            sims = [behavioural_similarity(p, s)["combined"] for s in selected]
            c = dict(comps[p.proposal_id], distinctness=round(1 - max(sims, default=0.0), 3))
            return sum(WEIGHTS[k] * v for k, v in c.items())

        remaining.sort(key=lambda p: (-total(p), p.proposal_id))
        p = remaining.pop(0)
        rank += 1
        d = decisions[p.proposal_id]
        sims = {s.proposal_id: behavioural_similarity(p, s) for s in selected}
        closest = max(sims.items(), key=lambda kv: kv[1]["combined"], default=(None, None))
        d.components = dict(comps[p.proposal_id],
                            distinctness=round(1 - (closest[1]["combined"] if closest[1] else 0), 3))
        d.score = round(sum(WEIGHTS[k] * v for k, v in d.components.items()), 4)
        d.rank = rank
        d.evidence = {**p.evidence, "implementation": impl[p.proposal_id]}
        if closest[1] and closest[1]["combined"] >= SIMILARITY_THRESHOLD:
            d.stage = "duplicate"
            d.reason = (f"near-duplicate of selected {closest[0]} "
                        f"(behavioural similarity {closest[1]['combined']} >= {SIMILARITY_THRESHOLD})")
            d.evidence["similarity"] = closest[1]
            continue
        if not impl[p.proposal_id].get("binds"):
            d.stage = "implementability"
            d.reason = impl[p.proposal_id].get("reason", "no verified implementation strategy")
            continue
        if len(selected) >= count:
            d.stage, d.reason = "rank", f"valid, but ranked below the {count} selected tasks"
            continue
        d.status, d.stage, d.reason = "selected", "selected", "passed every gate"
        selected.append(p)

    ordered = [decisions[p.proposal_id] for p in proposals]
    funnel = {}
    for d in ordered:
        funnel[d.stage] = funnel.get(d.stage, 0) + 1
    pairs = [
        {"a": a.proposal_id, "b": b.proposal_id, **behavioural_similarity(a, b)}
        for i, a in enumerate(selected) for b in selected[i + 1:]
    ]
    return {
        "count_requested": count,
        "proposals": len(proposals),
        "selected": [p.proposal_id for p in selected],
        "selected_proposals": selected,
        "decisions": ordered,
        "funnel": funnel,
        "selected_pairwise_similarity": pairs,
        "similarity_threshold": SIMILARITY_THRESHOLD,
        "weights": WEIGHTS,
        "complete": len(selected) == count,
    }
