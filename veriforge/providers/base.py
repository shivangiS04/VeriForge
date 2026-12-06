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
#: Generation model; override with VERIFORGE_MODEL or --model.
DEFAULT_MODEL = os.environ.get("VERIFORGE_MODEL", "claude-opus-5-5")
FEATURE_PROMPT_VERSION = "vf-harbor-features/2026.12.1"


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

    # ---- Harbor factory: structured feature proposal and synthesis ---------------
    def _call(self, system: str, user: str, max_tokens: int) -> str:
        payload = {"model": self.model, "max_tokens": max_tokens, "system": system,
                   "messages": [{"role": "user", "content": user}]}
        req = urllib.request.Request(
            ANTHROPIC_URL, data=json.dumps(payload).encode(), method="POST",
            headers={"content-type": "application/json", "x-api-key": self.api_key,
                     "anthropic-version": "2023-06-01"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            body = json.loads(resp.read().decode())
        return "".join(block.get("text", "") for block in body.get("content", []))

    @staticmethod
    def _json(text: str):
        start = min([i for i in (text.find("["), text.find("{")) if i >= 0], default=-1)
        if start < 0:
            raise ValueError("model reply contains no JSON")
        end = max(text.rfind("]"), text.rfind("}"))
        return json.loads(text[start:end + 1])

    PROPOSAL_SYSTEM = (
        "You propose realistic NEW FEATURES for an existing open-source Python library, for "
        "use as coding tasks. Never propose bug fixes, refactors, security exploits, features "
        "needing network access or credentials, or anything already present in the API "
        "summary you are given. Ground every proposal in symbols that exist in the summary. "
        "Reply with a JSON array only. Each item has keys: capability_id (snake_case), "
        "title, category, behaviour_class, capability, motivation, observable, "
        "integration_points (dotted names such as click.core.Group.get_command), "
        "probes (identifiers the feature would add to the public API), "
        "interaction_kinds (e.g. cli-invoke, help-output, usage-error)."
    )

    def propose_features(self, repo_summary: Dict, repository: str, limit: int = 8):
        """Ask the model for grounded feature proposals (structured JSON).

        Returns (proposals, info). Proposals are *candidates only*: they pass through the
        same grounding, scope, novelty and duplicate gates as catalog proposals, and none
        can become a task without an implementation proved by execution.
        """
        from ..harbor_factory.catalog import CapabilityEntry, Proposal

        info = {"provider": self.name, "model": self.model, "mode": "llm-assisted",
                "live_model_calls": True, "prompt_version": FEATURE_PROMPT_VERSION}
        user = json.dumps({"repository": repository, "api_summary": repo_summary,
                           "max_proposals": limit}, default=str)[:60000]
        try:
            items = self._json(self._call(self.PROPOSAL_SYSTEM, user, 4000))
        except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
            info.update(live_model_calls=False, error=f"{type(exc).__name__}: {exc}"[:300],
                        proposals_returned=0)
            return [], info
        proposals = []
        for item in items[:limit] if isinstance(items, list) else []:
            try:
                entry = CapabilityEntry(
                    capability_id="llm_" + str(item["capability_id"])[:40],
                    title=str(item["title"])[:120], kind="feature",
                    category=str(item.get("category", "feature")),
                    behaviour_class=str(item.get("behaviour_class", "unspecified")),
                    capability=str(item["capability"]), motivation=str(item.get("motivation", "")),
                    observable=str(item.get("observable", "")),
                    integration_points=[str(x) for x in item.get("integration_points", [])],
                    probes=[str(x) for x in item.get("probes", [])],
                    interaction_kinds=[str(x) for x in item.get("interaction_kinds", [])])
            except (KeyError, TypeError):
                continue
            proposals.append(Proposal(proposal_id="", source=f"llm:{self.model}", entry=entry))
        info["proposals_returned"] = len(proposals)
        return proposals, info

    SYNTHESIS_SYSTEM = (
        "You implement one feature in an existing Python library and write hidden pytest "
        "tests for it. Reply with JSON only, keys: title, summary, difficulty, category, "
        "slug, keywords, new_api, edits (list of {path, old, new}: each `old` must be copied "
        "verbatim from the provided file and occur exactly once), test_source (a pytest "
        "module that fails on the original code and passes with your edits, testing only "
        "public behaviour), instruction {objective, context, current_behaviour, "
        "requirements[], expected_behaviour, acceptance_criteria[], constraints[], "
        "compatibility[]}, mutants (list of {mutant_id, description, edits[]}: plausible "
        "incomplete implementations, applied on top of your edits, that your tests must "
        "detect). Do not modify existing tests."
    )

    def synthesize_feature(self, proposal: Dict, files: Dict[str, str]) -> Dict:
        """Ask the model for an implementation as anchored edits plus tests (JSON)."""
        user = json.dumps({"proposal": proposal, "files": files})[:180000]
        return self._json(self._call(self.SYNTHESIS_SYSTEM, user, 16000))


def provider_status() -> Dict:
    return {
        "deterministic": {"available": True, "live_model_calls": False},
        "anthropic": {
            "available": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "live_model_calls": True,
            "default_model": DEFAULT_MODEL,
            "reason": None if os.environ.get("ANTHROPIC_API_KEY") else "ANTHROPIC_API_KEY not set",
        },
    }


def get_provider(name: str = "deterministic", model: Optional[str] = None) -> Provider:
    if name in ("deterministic", "offline", "none"):
        return DeterministicProvider()
    if name == "anthropic":
        return AnthropicProvider(model=model or DEFAULT_MODEL)
    raise ProviderError(f"unknown provider {name!r} (available: deterministic, anthropic)")
