"""Renderers for the files of a Harbor v0.25.x task package."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from .baseline import TargetConfig
from .features.base import FeatureRecipe


def dockerfile(cfg: TargetConfig) -> str:
    rt = cfg.runtime
    system = " ".join(rt["system_packages"])
    python = " \\\n        ".join(rt["python_packages"])
    workdir = rt["workdir"]
    user = rt["agent_user"]
    return f"""# Agent environment for a VeriForge task generated from {cfg.repository}.
# Builds the organiser-approved baseline and nothing else: no reference solution and no
# verifier tests are copied into this image (Harbor uploads tests/ only to the separate
# verifier container, after the agent has finished).
FROM {rt["python_image"]}

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PIP_NO_CACHE_DIR=1 \\
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \\
    && apt-get install -y --no-install-recommends {system} \\
    && rm -rf /var/lib/apt/lists/*

ARG REPOSITORY_URL={cfg.repository_url}
ARG BASE_COMMIT={cfg.base_commit}

# Fetch exactly the approved commit (shallow, by SHA), verify it, and drop the remote so
# no later upstream history is present in the image.
RUN git init --quiet {workdir} \\
    && git -C {workdir} remote add origin "${{REPOSITORY_URL}}" \\
    && git -C {workdir} fetch --quiet --depth 1 origin "${{BASE_COMMIT}}" \\
    && git -C {workdir} checkout --quiet --detach FETCH_HEAD \\
    && test "$(git -C {workdir} rev-parse HEAD)" = "${{BASE_COMMIT}}" \\
    && git -C {workdir} remote remove origin \\
    && git config --system --add safe.directory {workdir}

RUN python -m pip install \\
        {python} \\
    && python -m pip install --no-build-isolation --no-deps -e {workdir}

RUN useradd --create-home --uid {rt["agent_uid"]} {user} \\
    && chown -R {user}:{user} {workdir}

WORKDIR {workdir}
"""


def solve_sh(cfg: TargetConfig) -> str:
    workdir = cfg.runtime["workdir"]
    return f"""#!/usr/bin/env bash
# Reference solution (oracle): apply the generated reference patch to the untouched
# baseline. Fails if the repository is not at the approved commit or if the patch does
# not apply cleanly.
set -euo pipefail

cd {workdir}
BASE_COMMIT="{cfg.base_commit}"
PATCH="$(dirname "$0")/reference.patch"

test "$(git rev-parse HEAD)" = "$BASE_COMMIT"
git apply --check --verbose "$PATCH"
git apply "$PATCH"
git --no-pager diff --stat
"""


def instruction_md(recipe: FeatureRecipe, cfg: TargetConfig) -> str:
    spec = recipe.instruction()

    def bullets(items: List[str]) -> str:
        return "\n".join(f"- {item}" for item in items)

    def numbered(items: List[str]) -> str:
        return "\n".join(f"{i}. {item}" for i, item in enumerate(items, 1))

    workdir = cfg.runtime["workdir"]
    sections = [
        f"# {recipe.title}",
        f"You are working in the `{cfg.repository}` repository (Click "
        f"{cfg.repository_version}), checked out at `{workdir}` at commit "
        f"`{cfg.base_commit}`. Click is installed in editable mode, so your changes take "
        f"effect immediately, and `pytest` is available "
        f"(`cd {workdir} && python -m pytest`).",
        "## Objective",
        spec.objective,
        "## Background",
        spec.context,
        "## Current behaviour",
        spec.current_behaviour,
        "## Requirements",
        numbered(spec.requirements),
        "## Example",
        spec.expected_behaviour,
        "## Acceptance criteria",
        bullets(spec.acceptance_criteria),
        "## Constraints",
        bullets(spec.constraints),
    ]
    if spec.compatibility:
        sections += ["## Compatibility", bullets(spec.compatibility)]
    sections += [
        "## How your work is evaluated",
        "After you finish, the contents of `src/` are copied into a fresh container built "
        "from the same baseline, where hidden feature tests for the requirements above and "
        "the relevant existing Click tests are run. Existing tests must keep passing. You "
        "may add or update tests and documentation in the repository, but only changes "
        "under `src/click/` are evaluated.",
    ]
    return "\n\n".join(sections) + "\n"


# --------------------------------------------------------------------------- #
# task.toml
# --------------------------------------------------------------------------- #
def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)  # TOML basic strings share JSON escapes
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(v)}" for k, v in value.items()) + " }"
    raise TypeError(f"unsupported TOML value {value!r}")


def _table(name: str, values: Dict[str, Any]) -> str:
    lines = [f"[{name}]"]
    lines += [f"{k} = {_toml_value(v)}" for k, v in values.items()]
    return "\n".join(lines)


def task_toml(
    *,
    schema_version: str,
    task_name: str,
    recipe: FeatureRecipe,
    cfg: TargetConfig,
    metadata: Dict[str, Any],
) -> str:
    h = cfg.harbor
    rt = cfg.runtime
    top = [
        "# Harbor v0.25.x task configuration, generated by VeriForge. Field names follow",
        "# harbor.models.task.config.TaskConfig (schema_version " + schema_version + ").",
        f"schema_version = {_toml_value(schema_version)}",
        # Separate-mode verifier: only the agent's source tree is carried over.
        "artifacts = [" + _toml_value({"source": f"{rt['workdir']}/src",
                                        "exclude": ["__pycache__", "*.pyc"]}) + "]",
    ]
    tables = [
        _table("task", {
            "name": task_name,
            "version": "1.0.0",
            "description": recipe.summary,
            "authors": [{"name": "VeriForge task factory"}],
            "keywords": list(recipe.keywords),
        }),
        _table("metadata", metadata),
        _table("verifier", {
            "timeout_sec": float(h["verifier_timeout_sec"]),
            "environment_mode": "separate",
            "network_mode": "no-network",
        }),
        _table("agent", {
            "timeout_sec": float(h["agent_timeout_sec"]),
            "user": rt["agent_user"],
        }),
        _table("environment", {
            "network_mode": "no-network",
            "build_timeout_sec": float(h["build_timeout_sec"]),
            "os": "linux",
            "cpus": h["cpus"],
            "memory_mb": h["memory_mb"],
            "workdir": rt["workdir"],
        }),
    ]
    return "\n".join(top) + "\n\n" + "\n\n".join(tables) + "\n"
