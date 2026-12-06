"""Exact-baseline acquisition and verification.

The competition requires one organiser-approved commit. This module never substitutes a
branch head or a tag: it fetches exactly ``base_commit`` (shallow, by SHA), checks it out
detached, and refuses to continue unless ``git rev-parse HEAD`` equals the approved SHA
and the tree is clean.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

from ..ingest import ingest

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGETS_DIR = REPO_ROOT / "configs" / "targets"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class BaselineError(RuntimeError):
    pass


@dataclass
class TargetConfig:
    target_id: str
    repository: str
    repository_url: str
    repository_version: str
    base_commit: str
    license: str
    approval: str
    package_name: str
    package_dir: str
    tests_dir: str
    upstream_ref: Optional[str]
    runtime: Dict
    invariant_tests: List[str]
    harbor: Dict

    @classmethod
    def load(cls, name_or_path: str) -> "TargetConfig":
        path = Path(name_or_path)
        if not path.exists():
            candidate = TARGETS_DIR / f"{name_or_path.split('/')[-1]}.json"
            if not candidate.exists():
                raise BaselineError(f"no target configuration for {name_or_path!r} "
                                    f"(looked in {TARGETS_DIR})")
            path = candidate
        data = json.loads(path.read_text())
        known = {f for f in cls.__dataclass_fields__}
        cfg = cls(**{k: v for k, v in data.items() if k in known})
        if not SHA_RE.match(cfg.base_commit):
            raise BaselineError(f"base_commit must be a full 40-character SHA, got "
                                f"{cfg.base_commit!r}")
        return cfg


@dataclass
class BaselineRecord:
    repository: str
    repository_url: str
    expected_commit: str
    commit: str
    tree: str
    clean: bool
    origin_url: Optional[str]
    version: Optional[str]
    license: Optional[str]
    describe: Optional[str]
    commit_date: Optional[str]
    commit_subject: Optional[str]
    content_hash: str
    file_count: int
    checkout_dir: str
    verification_command: str
    verified_at: str
    checks: Dict[str, bool] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return all(self.checks.values())

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["ok"] = self.ok
        return d


def _git(cwd: Path, *args: str, check: bool = True, timeout: int = 300) -> str:
    proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                          timeout=timeout)
    if check and proc.returncode != 0:
        raise BaselineError(f"git {' '.join(args)} failed: {proc.stderr.strip()[-400:]}")
    return proc.stdout.strip()


def prepare_checkout(cfg: TargetConfig, workspace: Path, fetch_upstream: bool = True) -> Path:
    """Create (or reuse) ``workspace/<target>-<sha12>`` at exactly ``cfg.base_commit``."""
    checkout = workspace / f"{cfg.target_id}-{cfg.base_commit[:12]}"
    if (checkout / ".git").exists():
        head = _git(checkout, "rev-parse", "HEAD", check=False)
        dirty = _git(checkout, "status", "--porcelain", check=False)
        if head != cfg.base_commit or dirty:
            raise BaselineError(
                f"existing checkout {checkout} is at {head or '?'} "
                f"({'dirty' if dirty else 'clean'}); refusing to reuse it. Remove it to re-clone."
            )
    else:
        checkout.mkdir(parents=True, exist_ok=True)
        _git(checkout, "init", "--quiet")
        _git(checkout, "remote", "add", "origin", cfg.repository_url)
        # Fetch the approved commit by SHA only: no branch head can sneak in.
        _git(checkout, "fetch", "--quiet", "--depth", "1", "origin", cfg.base_commit, timeout=900)
        _git(checkout, "checkout", "--quiet", "--detach", "FETCH_HEAD")
    if fetch_upstream and cfg.upstream_ref:
        # Separate ref, used only by the novelty screen ("is it already upstream?").
        _git(checkout, "fetch", "--quiet", "--depth", "1", "origin",
             f"+refs/heads/{cfg.upstream_ref}:refs/veriforge/upstream", check=False, timeout=900)
    return checkout


def upstream_commit(checkout: Path) -> Optional[str]:
    out = _git(checkout, "rev-parse", "--verify", "--quiet", "refs/veriforge/upstream", check=False)
    return out or None


def verify_baseline(cfg: TargetConfig, checkout: Path) -> BaselineRecord:
    commit = _git(checkout, "rev-parse", "HEAD")
    tree = _git(checkout, "rev-parse", "HEAD^{tree}")
    dirty = _git(checkout, "status", "--porcelain", "--untracked-files=all")
    origin = _git(checkout, "remote", "get-url", "origin", check=False) or None
    describe = _git(checkout, "describe", "--tags", "--always", check=False) or None
    date = _git(checkout, "log", "-1", "--format=%cI", check=False) or None
    subject = _git(checkout, "log", "-1", "--format=%s", check=False) or None

    version = license_ = None
    pyproject = checkout / "pyproject.toml"
    if pyproject.exists() and tomllib is not None:
        project = tomllib.loads(pyproject.read_text()).get("project", {})
        version = project.get("version")
        lic = project.get("license")
        license_ = lic if isinstance(lic, str) else (lic or {}).get("text")

    ctx = ingest(str(checkout))
    record = BaselineRecord(
        repository=cfg.repository,
        repository_url=cfg.repository_url,
        expected_commit=cfg.base_commit,
        commit=commit,
        tree=tree,
        clean=not dirty,
        origin_url=origin,
        version=version,
        license=license_,
        describe=describe,
        commit_date=date,
        commit_subject=subject,
        content_hash=ctx.content_hash,
        file_count=ctx.file_count,
        checkout_dir=str(checkout),
        verification_command=(
            f"git -C <checkout> rev-parse HEAD  # must print {cfg.base_commit}"
        ),
        verified_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    record.checks = {
        "commit_matches_approved_sha": commit == cfg.base_commit,
        "working_tree_clean": record.clean,
        "origin_is_designated_repository": (origin or "").rstrip("/").removesuffix(".git")
        == cfg.repository_url.rstrip("/"),
        "version_matches": version == cfg.repository_version,
        "license_matches": license_ == cfg.license,
    }
    return record
