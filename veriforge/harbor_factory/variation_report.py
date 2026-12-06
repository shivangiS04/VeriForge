"""Variation analysis of the *built* tasks, from their actual artefacts.

Text similarity alone cannot tell two features apart, so each task is fingerprinted by:

* the source symbols its reference patch adds or modifies (AST diff),
* the APIs its hidden tests exercise (attribute/function names used in the test module),
* its acceptance-criteria text (bigram shingles),
* the kinds of observable interaction its tests use (CLI invocation, help output, ...),
* its engineering category.

Pairwise similarity is a weighted blend of the Jaccard overlaps; every component is
reported so a reader can see *why* two tasks differ.
"""

from __future__ import annotations

import ast
from collections import Counter
from itertools import combinations
from typing import Dict, List, Tuple

from ..variation import _entropy, _jaccard, _normalize, _shingles
from .features.base import FeatureRecipe

WEIGHTS = {"changed_symbols": 0.30, "test_api_usage": 0.20, "acceptance_text": 0.20,
           "interaction_kinds": 0.15, "category": 0.15}
NEAR_DUPLICATE = 0.5
GENERIC = {"click", "invoke", "output", "exit_code", "CliRunner", "command", "option",
           "echo", "append", "startswith", "splitlines", "strip", "index", "raises", "mark",
           "parametrize", "pytest", "argument", "group", "Context", "lower", "value", "items",
           "write", "join", "fixture", "chdir", "lstrip"}


def test_api_usage(source: str) -> set:
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.keyword) and node.arg:
            names.add(f"kw:{node.arg}")
    return names - GENERIC


def fingerprint(task: Dict, recipe: FeatureRecipe, selection: Dict) -> Dict:
    changed = set()
    for rel, delta in selection.get("changed_symbols", {}).items():
        for q in delta["added"] + delta["modified"]:
            changed.add(f"{rel}:{q}")
    spec = recipe.instruction()
    return {
        "task_id": task["task_id"],
        "category": recipe.category,
        "difficulty": recipe.difficulty,
        "changed_symbols": changed,
        "test_api_usage": test_api_usage(recipe.test_source()),
        "acceptance_text": _shingles(_normalize(" ".join(spec.acceptance_criteria))),
        "interaction_kinds": set(recipe.interaction_kinds),
        "files": set(recipe.touched_files()),
        "new_api": set(recipe.new_api),
    }


def pair(a: Dict, b: Dict) -> Dict:
    comp = {
        "changed_symbols": _jaccard(a["changed_symbols"], b["changed_symbols"]),
        "test_api_usage": _jaccard(a["test_api_usage"], b["test_api_usage"]),
        "acceptance_text": _jaccard(a["acceptance_text"], b["acceptance_text"]),
        "interaction_kinds": _jaccard(a["interaction_kinds"], b["interaction_kinds"]),
        "category": 1.0 if a["category"] == b["category"] else 0.0,
    }
    combined = sum(WEIGHTS[k] * v for k, v in comp.items())
    return {"a": a["task_id"], "b": b["task_id"],
            **{k: round(v, 3) for k, v in comp.items()},
            "shared_changed_symbols": sorted(a["changed_symbols"] & b["changed_symbols"]),
            "combined": round(combined, 3), "near_duplicate": combined >= NEAR_DUPLICATE}


def task_variation(items: List[Tuple[Dict, FeatureRecipe, Dict]]) -> Dict:
    prints = [fingerprint(*item) for item in items]
    pairs = [pair(a, b) for a, b in combinations(prints, 2)]
    combined = [p["combined"] for p in pairs] or [0.0]
    categories = Counter(p["category"] for p in prints)
    difficulties = Counter(p["difficulty"] for p in prints)
    files = Counter(f for p in prints for f in p["files"])
    return {
        "task_count": len(prints),
        "weights": WEIGHTS,
        "near_duplicate_threshold": NEAR_DUPLICATE,
        "mean_similarity": round(sum(combined) / len(combined), 3),
        "max_similarity": round(max(combined), 3),
        "min_similarity": round(min(combined), 3),
        "near_duplicate_pairs": [p for p in pairs if p["near_duplicate"]],
        "distinct_categories": len(categories),
        "category_distribution": dict(categories),
        "category_entropy": _entropy(categories),
        "difficulty_distribution": dict(difficulties),
        "difficulty_entropy": _entropy(difficulties),
        "files_touched": dict(files),
        "new_api_per_task": {p["task_id"]: sorted(p["new_api"]) for p in prints},
        "changed_symbols_per_task": {p["task_id"]: sorted(p["changed_symbols"]) for p in prints},
        "pairs": pairs,
    }
