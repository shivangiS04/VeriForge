"""Provider abstraction: honest labelling and safe fallback."""
import pytest

from veriforge.models import TaskSpec
from veriforge.providers import ProviderError, get_provider, provider_status
from veriforge.providers.base import AnthropicProvider, DeterministicProvider


def _spec():
    return TaskSpec(task_id="VF-X", title="t", category="feature_implementation",
                    difficulty="easy", problem_statement="p" * 200, business_context="b" * 150,
                    existing_behavior="e", expected_behavior="x")


def test_default_provider_is_offline_and_says_so():
    p = get_provider("deterministic")
    assert isinstance(p, DeterministicProvider)
    assert p.describe()["live_model_calls"] is False
    spec = p.refine_spec(_spec(), {})
    assert "offline" in spec.prose_source and "no model call" in spec.prose_source


def test_deterministic_provider_does_not_alter_the_spec():
    before = _spec()
    after = get_provider("deterministic").refine_spec(_spec(), {})
    assert after.problem_statement == before.problem_statement
    assert after.acceptance_criteria == before.acceptance_criteria


def test_unknown_provider_is_rejected():
    with pytest.raises(ProviderError):
        get_provider("gpt-whatever")


def test_anthropic_provider_requires_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="ANTHROPIC_API_KEY"):
        get_provider("anthropic")


def test_provider_status_reports_availability(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    status = provider_status()
    assert status["deterministic"]["available"] is True
    assert status["anthropic"]["available"] is False
    assert "ANTHROPIC_API_KEY" in status["anthropic"]["reason"]


def test_live_provider_failure_degrades_honestly(monkeypatch):
    """A failed model call must fall back to template prose and label it as such."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    provider = AnthropicProvider()

    def boom(*a, **k):
        raise OSError("network disabled in tests")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    spec = provider.refine_spec(_spec(), {})
    assert "offline fallback" in spec.prose_source
    assert "anthropic call failed" in spec.prose_source
    assert spec.problem_statement.startswith("p")      # untouched


def test_live_provider_labels_model_added_criteria(monkeypatch):
    """Model-authored criteria are marked prose-only so they are never mistaken for evidence."""
    import io
    import json
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    provider = AnthropicProvider()
    payload = {"content": [{"text": json.dumps({
        "problem_statement": "A rewritten statement that is comfortably long enough to be used. " * 3,
        "business_context": "A rewritten business context that is long enough to be accepted here.",
        "extra_acceptance_criteria": ["The endpoint returns 404 for an unknown identifier."],
    })}]}

    class FakeResponse(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr("urllib.request.urlopen",
                        lambda *a, **k: FakeResponse(json.dumps(payload).encode()))
    spec = provider.refine_spec(_spec(), {})
    assert spec.problem_statement.startswith("A rewritten statement")
    assert spec.prose_source.startswith("anthropic:")
    assert "live model call" in spec.prose_source
    assert "prose-only" in spec.acceptance_criteria[-1]
    assert "not machine-verified" in spec.acceptance_criteria[-1]
