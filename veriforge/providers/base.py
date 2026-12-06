"""Provider abstraction for the *prose* layer of task generation.

Division of labour, stated plainly:

* The **executable** artefacts - the reference patch and the acceptance tests - are
  synthesised by VeriForge's analyzer-grounded recipe engine. They are bound to verified
  source anchors in the target repository and are always proved by execution.
* The **prose** layer - problem statement, business context and narrative framing - can
  optionally be rewritten by an LLM provider for a specific audience or house style.

This split is deliberate: an LLM may improve how a task reads, but it is never trusted to
assert that a task is valid. Every challenge passes or fails on the validation engine's
execution evidence, whichever provider wrote the words.

Each spec records `prose_source`, so a run never misrepresents template output as live
model output.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Dict, List, Optional

from ..models import TaskSpec

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"


class ProviderError(RuntimeError):
    pass


class Provider:
    name = "abstract"
    live = False

    def describe(self) -> Dict:
        return {"provider": self.name, "live_model_calls": self.live}

    def refine_spec(self, spec: TaskSpec, repo_summary: Dict) -> TaskSpec:
        raise NotImplementedError


class DeterministicProvider(Provider):
    """Offline default: the recipe's own grounded prose, verbatim.

    No model is contacted. Output is reproducible for a given repository content hash.
    """

    name = "deterministic-analyzer"
    live = False

    def refine_spec(self, spec: TaskSpec, repo_summary: Dict) -> TaskSpec:
        spec.prose_source = "deterministic-template (offline, no model call)"
        return spec


class AnthropicProvider(Provider):
    """Optional prose refinement through the Anthropic Messages API.

    Requires ANTHROPIC_API_KEY. The model may rewrite three narrative fields and propose
    extra *prose* acceptance criteria; it cannot touch the reference patch, the tests or
    any field the validator depends on. Any failure degrades to the deterministic prose
    and is recorded honestly in `prose_source`.
    """

    name = "anthropic"
    live = True

    SYSTEM = (
        "You are a staff engineer writing a work ticket for a teammate. You will be given a "
        "task specification that was derived by static analysis of a real repository. Rewrite "
        "only the narrative fields to read like a ticket from that codebase's own team. Keep "
        "every fact, file path, symbol name and number exactly as given. Never reveal or hint "
        "at the implementation approach. Reply with JSON only, with keys "
        "problem_statement, business_context and extra_acceptance_criteria (a list of at most "
        "three additional, concretely checkable criteria that do not contradict the existing ones)."
    )

    def __init__(self, model: str = DEFAULT_MODEL, timeout: int = 60):
        self.api_key = os.environ.get("ANTHROPIC_API_KEY")
        self.model = model
        self.timeout = timeout
        if not self.api_key:
            raise ProviderError(
                "ANTHROPIC_API_KEY is not set; use --provider deterministic for offline runs"
            )

    def describe(self) -> Dict:
        return {"provider": self.name, "live_model_calls": True, "model": self.model}

    def refine_spec(self, spec: TaskSpec, repo_summary: Dict) -> TaskSpec:
        payload = {
            "model": self.model,
            "max_tokens": 1500,
            "system": self.SYSTEM,
            "messages": [{
                "role": "user",
                "content": json.dumps({
                    "repository": repo_summary,
                    "task": {
                        "title": spec.title,
                        "category": spec.category,
                        "difficulty": spec.difficulty,
                        "problem_statement": spec.problem_statement,
                        "business_context": spec.business_context,
                        "existing_behavior": spec.existing_behavior,
                        "expected_behavior": spec.expected_behavior,
                        "functional_requirements": spec.functional_requirements,
                        "acceptance_criteria": spec.acceptance_criteria,
                        "relevant_modules": spec.relevant_modules,
                    },
                }, indent=2),
            }],
        }
        try:
            req = urllib.request.Request(
                ANTHROPIC_URL,
                data=json.dumps(payload).encode(),
                headers={
                    "content-type": "application/json",
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode())
            text = "".join(block.get("text", "") for block in body.get("content", []))
            data = json.loads(text[text.index("{"):text.rindex("}") + 1])
        except (urllib.error.URLError, json.JSONDecodeError, ValueError, KeyError, OSError) as exc:
            spec.prose_source = (
                f"deterministic-template (offline fallback; {self.name} call failed: "
                f"{type(exc).__name__})"
            )
            return spec

        if isinstance(data.get("problem_statement"), str) and len(data["problem_statement"]) > 120:
            spec.problem_statement = data["problem_statement"].strip()
        if isinstance(data.get("business_context"), str) and len(data["business_context"]) > 80:
            spec.business_context = data["business_context"].strip()
        extra = data.get("extra_acceptance_criteria")
        if isinstance(extra, list):
            spec.acceptance_criteria += [
                f"{c.strip()} [prose-only, added by {self.name}: not machine-verified]"
                for c in extra[:3] if isinstance(c, str) and len(c.strip()) > 15
            ]
        spec.prose_source = f"{self.name}:{self.model} (live model call; prose fields only)"
        return spec


def provider_status() -> Dict:
    return {
        "deterministic": {"available": True, "live_model_calls": False},
        "anthropic": {
            "available": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "live_model_calls": True,
            "reason": None if os.environ.get("ANTHROPIC_API_KEY") else "ANTHROPIC_API_KEY not set",
        },
    }


def get_provider(name: str = "deterministic", model: Optional[str] = None) -> Provider:
    if name in ("deterministic", "offline", "none"):
        return DeterministicProvider()
    if name == "anthropic":
        return AnthropicProvider(model=model or DEFAULT_MODEL)
    raise ProviderError(f"unknown provider {name!r} (available: deterministic, anthropic)")
