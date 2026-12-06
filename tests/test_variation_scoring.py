"""Variation engine and the quality-score gate."""
import copy

from veriforge.models import QualityScore, ValidationResult
from veriforge.scoring import score_challenge
from veriforge.variation import (NEAR_DUPLICATE_THRESHOLD, analyse_variation,
                                 challenge_fingerprint, deduplicate, pairwise_similarity)


def _built(ctx, recipes):
    return [r.build(ctx, r.bind(ctx)) for r in recipes if r.bind(ctx)]


def test_identical_challenges_are_near_duplicates(ctx, recipes):
    ch = _built(ctx, recipes)[0]
    sim = pairwise_similarity(challenge_fingerprint(ch), challenge_fingerprint(copy.deepcopy(ch)))
    assert sim["combined"] > 0.95 and sim["near_duplicate"]


def test_reworded_duplicate_is_still_caught(ctx, recipes):
    ch = _built(ctx, recipes)[0]
    twin = copy.deepcopy(ch)
    twin.spec.task_id += "-twin"
    twin.spec.title = "Please add promotional code handling to the checkout flow"
    sim = pairwise_similarity(challenge_fingerprint(ch), challenge_fingerprint(twin))
    assert sim["near_duplicate"], sim


def test_distinct_challenges_are_far_apart(ctx, recipes):
    built = _built(ctx, recipes)
    report = analyse_variation(built)
    assert report["near_duplicate_pairs"] == []
    assert report["max_similarity"] < NEAR_DUPLICATE_THRESHOLD
    assert report["distinct_categories"] >= 5


def test_variation_report_is_complete(ctx, recipes):
    report = analyse_variation(_built(ctx, recipes))
    for key in ("mean_similarity", "category_entropy", "difficulty_entropy",
                "modules_touched", "distinct_scenario_kinds", "verdict"):
        assert key in report
    assert report["pair_count"] == report["challenge_count"] * (report["challenge_count"] - 1) // 2


def test_deduplicate_drops_the_twin(ctx, recipes):
    built = _built(ctx, recipes)
    twin = copy.deepcopy(built[0])
    twin.spec.task_id += "-twin"
    kept, dropped = deduplicate(built + [twin])
    assert len(kept) == len(built)
    assert dropped and dropped[0]["task_id"] == twin.spec.task_id


def test_score_components_are_explained_and_weighted(ctx, recipes):
    q = score_challenge(_built(ctx, recipes)[0], ctx)
    assert 0 <= q.total <= 100
    assert abs(sum(c["weight"] for c in q.components.values()) - 1.0) < 1e-6
    for comp in q.components.values():
        assert comp["reason"] and comp["source"] in ("artifact", "artifact+execution")


def test_a_failed_validation_gates_the_band_however_high_the_score(ctx, recipes):
    ch = _built(ctx, recipes)[0]
    bad = ValidationResult(task_id=ch.spec.task_id, verdict="REJECTED",
                           reasons=["reference failed"])
    q = score_challenge(ch, ctx, bad)
    assert q.total > 60                      # the artefact itself is good
    assert q.band.startswith("GATED")        # but execution evidence overrides it
    assert "REJECTED" in q.band


def test_thin_spec_scores_lower_than_a_full_one(ctx, recipes):
    ch = _built(ctx, recipes)[0]
    thin = copy.deepcopy(ch)
    thin.spec.acceptance_criteria = ["it works"]
    thin.spec.functional_requirements = []
    thin.spec.business_context = ""
    assert score_challenge(thin, ctx).total < score_challenge(ch, ctx).total
