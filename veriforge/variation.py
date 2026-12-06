"""Variation and Diversity Engine.

Measures whether a challenge set is genuinely varied rather than the same task reworded.
Similarity blends normalised text overlap, repository-file overlap and categorical identity;
near-duplicates above the threshold are reported and can be dropped.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

from .models import Challenge

STOPWORDS = set("""a an the and or but if then than that this these those of to in on for with
is are was were be been being it its as at by from into over under not no do does must should
when which who whom whose while must shall may can will would there their them they he she you
we i our your his her must also such only same other more most any each both few own so too very""".split())

TEXT_WEIGHT, FILE_WEIGHT, CATEGORY_WEIGHT = 0.5, 0.3, 0.2
NEAR_DUPLICATE_THRESHOLD = 0.55


def _normalize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z_][a-z0-9_]+", text.lower())
    return [t for t in tokens if t not in STOPWORDS and len(t) > 2]


def _shingles(tokens: List[str], n: int = 2) -> set:
    if len(tokens) < n:
        return set(tokens)
    return {" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def _jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def challenge_fingerprint(ch: Challenge) -> Dict:
    s = ch.spec
    text = " ".join([s.title, s.problem_statement, s.expected_behavior]
                    + s.functional_requirements + s.acceptance_criteria)
    tokens = _normalize(text)
    return {
        "task_id": s.task_id,
        "category": s.category,
        "difficulty": s.difficulty,
        "shingles": _shingles(tokens),
        "files": {op.path for op in ch.patch} | set(s.relevant_modules),
        "scenario_kinds": set(ch.tests.scenario_kinds),
        "token_count": len(tokens),
    }


def pairwise_similarity(a: Dict, b: Dict) -> Dict:
    text = _jaccard(a["shingles"], b["shingles"])
    files = _jaccard(a["files"], b["files"])
    category = 1.0 if a["category"] == b["category"] else 0.0
    combined = TEXT_WEIGHT * text + FILE_WEIGHT * files + CATEGORY_WEIGHT * category
    return {
        "a": a["task_id"], "b": b["task_id"],
        "text_similarity": round(text, 4),
        "file_overlap": round(files, 4),
        "same_category": bool(category),
        "combined": round(combined, 4),
        "near_duplicate": combined >= NEAR_DUPLICATE_THRESHOLD,
    }


def _entropy(counts: Counter) -> float:
    total = sum(counts.values())
    if total <= 1 or len(counts) <= 1:
        return 0.0
    h = -sum((c / total) * math.log2(c / total) for c in counts.values())
    return round(h / math.log2(len(counts)), 4)


def analyse_variation(challenges: List[Challenge]) -> Dict:
    prints = [challenge_fingerprint(c) for c in challenges]
    pairs = [
        pairwise_similarity(prints[i], prints[j])
        for i in range(len(prints)) for j in range(i + 1, len(prints))
    ]
    combined = [p["combined"] for p in pairs] or [0.0]
    categories = Counter(p["category"] for p in prints)
    difficulties = Counter(p["difficulty"] for p in prints)
    modules = Counter(f for p in prints for f in p["files"])
    scenario_kinds = set().union(*[p["scenario_kinds"] for p in prints]) if prints else set()

    return {
        "challenge_count": len(prints),
        "pair_count": len(pairs),
        "mean_similarity": round(sum(combined) / len(combined), 4),
        "max_similarity": round(max(combined), 4),
        "min_similarity": round(min(combined), 4),
        "near_duplicate_pairs": [p for p in pairs if p["near_duplicate"]],
        "near_duplicate_threshold": NEAR_DUPLICATE_THRESHOLD,
        "distinct_categories": len(categories),
        "category_distribution": dict(categories),
        "category_entropy": _entropy(categories),
        "distinct_difficulties": len(difficulties),
        "difficulty_distribution": dict(difficulties),
        "difficulty_entropy": _entropy(difficulties),
        "modules_touched": len(modules),
        "module_distribution": dict(sorted(modules.items(), key=lambda kv: -kv[1])),
        "distinct_scenario_kinds": len(scenario_kinds),
        "scenario_kinds": sorted(scenario_kinds),
        "pairs": pairs,
        "verdict": _verdict(pairs, categories, modules),
    }


def _verdict(pairs: List[Dict], categories: Counter, modules: Counter) -> str:
    dupes = [p for p in pairs if p["near_duplicate"]]
    if dupes:
        return f"{len(dupes)} near-duplicate pair(s) detected above the similarity threshold"
    return (f"no near-duplicates; {len(categories)} engineering categories across "
            f"{len(modules)} repository files")


def deduplicate(challenges: List[Challenge]) -> Tuple[List[Challenge], List[Dict]]:
    """Greedily keep the first of each near-duplicate cluster."""
    kept: List[Challenge] = []
    kept_prints: List[Dict] = []
    dropped: List[Dict] = []
    for ch in challenges:
        fp = challenge_fingerprint(ch)
        clash: Optional[Dict] = None
        for other in kept_prints:
            sim = pairwise_similarity(fp, other)
            if sim["near_duplicate"]:
                clash = sim
                break
        if clash:
            dropped.append({"task_id": ch.spec.task_id, "reason": "near_duplicate", **clash})
        else:
            kept.append(ch)
            kept_prints.append(fp)
    return kept, dropped
