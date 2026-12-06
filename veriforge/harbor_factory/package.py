"""Write one Harbor v0.25.x task package.

The canonical directory layout comes from ``harbor task init`` itself (run in a scratch
directory); VeriForge then fills in every file. Template files the scaffold creates but a
VeriForge task does not use (the scaffold's placeholder tests and its separate verifier
Dockerfile, since the verifier reuses the environment image) are removed, and the result
is checked against Harbor's own loader and linter by the caller.
"""

from __future__ import annotations

import json
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Dict, List

from . import harbor_cli, templates
from .baseline import TargetConfig
from .features.base import FeatureRecipe

ASSETS = Path(__file__).resolve().parent / "assets"
SCAFFOLD_DROP = ("tests/test_outputs.py", "tests/Dockerfile", "README.md")


def _executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def scaffold(task_dir: Path, task_name: str, description: str) -> Dict:
    """Create ``task_dir`` from ``harbor task init`` output. Returns the scaffold record."""
    with tempfile.TemporaryDirectory(prefix="vf-harbor-init-") as tmp:
        proc = harbor_cli.task_init(Path(tmp), task_name, description)
        created = Path(tmp) / task_name.split("/", 1)[-1]
        if not created.is_dir():
            raise harbor_cli.HarborError(f"harbor task init did not create {created}")
        scaffold_files = sorted(str(p.relative_to(created)) for p in created.rglob("*")
                                if p.is_file() and "__pycache__" not in p.parts)
        schema_version = None
        for line in (created / "task.toml").read_text().splitlines():
            if line.startswith("schema_version"):
                schema_version = line.split("=", 1)[1].strip().strip('"')
        if task_dir.exists():
            shutil.rmtree(task_dir)
        shutil.copytree(created, task_dir, ignore=shutil.ignore_patterns("__pycache__"))
    for rel in SCAFFOLD_DROP:
        (task_dir / rel).unlink(missing_ok=True)
    return {"command": f"harbor task init {task_name} --verifier-mode separate",
            "scaffold_files": scaffold_files, "schema_version": schema_version,
            "removed_template_files": list(SCAFFOLD_DROP), "stdout_tail": proc.stdout[-600:]}


def write_package(
    *,
    task_dir: Path,
    task_name: str,
    recipe: FeatureRecipe,
    cfg: TargetConfig,
    patch_text: str,
    fail_to_pass: List[str],
    pass_to_pass: List[str],
    metadata: Dict,
) -> Dict:
    record = scaffold(task_dir, task_name, recipe.summary)
    (task_dir / "instruction.md").write_text(templates.instruction_md(recipe, cfg))
    (task_dir / "task.toml").write_text(templates.task_toml(
        schema_version=record["schema_version"] or "1.4", task_name=task_name,
        recipe=recipe, cfg=cfg, metadata=metadata))

    env_dir = task_dir / "environment"
    env_dir.mkdir(exist_ok=True)
    (env_dir / "Dockerfile").write_text(templates.dockerfile(cfg))

    sol = task_dir / "solution"
    sol.mkdir(exist_ok=True)
    (sol / "solve.sh").write_text(templates.solve_sh(cfg))
    _executable(sol / "solve.sh")
    (sol / "reference.patch").write_text(patch_text)

    tests = task_dir / "tests"
    tests.mkdir(exist_ok=True)
    shutil.copy(ASSETS / "test.sh", tests / "test.sh")
    _executable(tests / "test.sh")
    shutil.copy(ASSETS / "grade.py", tests / "grade.py")
    shutil.copy(ASSETS / "vf_report.py", tests / "vf_report.py")
    (tests / recipe.test_file).write_text(recipe.test_source())
    (tests / "fail_to_pass.json").write_text(json.dumps(fail_to_pass, indent=2) + "\n")
    (tests / "pass_to_pass.json").write_text(json.dumps(pass_to_pass, indent=2) + "\n")

    record["files"] = sorted(str(p.relative_to(task_dir)) for p in task_dir.rglob("*")
                             if p.is_file())
    return record
