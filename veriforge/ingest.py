"""Repository Intelligence Engine: ingest a local path, Git URL or archive."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Tuple

from .analysis.python_analyzer import analyze_python_module
from .models import ModuleInfo, RepoContext

# Directories never worth reading, regardless of .gitignore.
HARD_EXCLUDE_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", "node_modules", "venv", ".venv", "env", ".tox", "dist",
    "build", ".next", ".nuxt", "target", "coverage", "htmlcov", ".idea",
    ".vscode", ".gradle", "vendor", ".terraform", "site-packages", ".DS_Store",
    ".veriforge",
}

SECRET_PATTERNS = [
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*",
    "credentials.json", "secrets.*", "*.keystore", ".npmrc", ".netrc",
]

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".pdf", ".zip", ".gz",
    ".tgz", ".bz2", ".xz", ".7z", ".jar", ".war", ".so", ".dylib", ".dll",
    ".exe", ".bin", ".class", ".pyc", ".woff", ".woff2", ".ttf", ".eot",
    ".mp3", ".mp4", ".mov", ".avi", ".db", ".sqlite", ".sqlite3", ".parquet",
}

LANG_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java",
    ".go": "Go", ".rb": "Ruby", ".rs": "Rust", ".php": "PHP",
    ".cs": "C#", ".kt": "Kotlin", ".c": "C", ".cpp": "C++", ".h": "C/C++",
    ".sql": "SQL", ".sh": "Shell", ".html": "HTML", ".css": "CSS",
}

MAX_FILE_BYTES = 400_000
MAX_FILES = 4000

FRAMEWORK_MARKERS = {
    "flask": "Flask", "fastapi": "FastAPI", "django": "Django",
    "starlette": "Starlette", "sqlalchemy": "SQLAlchemy", "pydantic": "Pydantic",
    "express": "Express", "react": "React", "next": "Next.js", "vue": "Vue",
    "nestjs": "NestJS", "spring-boot": "Spring Boot", "gin-gonic": "Gin",
    "rails": "Rails", "pytest": "pytest", "jest": "Jest", "vitest": "Vitest",
    "mocha": "Mocha", "unittest": "unittest",
}


class IngestError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# source acquisition
# --------------------------------------------------------------------------- #
def resolve_source(source: str, workdir: Optional[str] = None) -> Tuple[str, Optional[str]]:
    """Return (local_path, cleanup_dir) for a path, Git URL or archive."""
    if re.match(r"^(https?://|git@|ssh://)", source):
        dest = tempfile.mkdtemp(prefix="vf-clone-", dir=workdir)
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", source, dest],
                check=True, capture_output=True, timeout=180,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            shutil.rmtree(dest, ignore_errors=True)
            raise IngestError(f"git clone failed for {source}: {exc}") from exc
        return dest, dest

    path = Path(source).expanduser().resolve()
    if not path.exists():
        raise IngestError(f"source does not exist: {source}")

    if path.is_file() and path.suffix.lower() in {".zip", ".tar", ".gz", ".tgz", ".bz2"}:
        dest = tempfile.mkdtemp(prefix="vf-archive-", dir=workdir)
        _safe_extract(path, dest)
        inner = [p for p in Path(dest).iterdir() if p.is_dir()]
        root = str(inner[0]) if len(inner) == 1 else dest
        return root, dest

    if path.is_dir():
        return str(path), None
    raise IngestError(f"unsupported source: {source}")


def _safe_extract(archive: Path, dest: str) -> None:
    """Extract an archive, refusing anything that could write outside `dest`.

    Three separate escapes are blocked:

    * absolute member names and `..` components;
    * names that resolve outside the destination;
    * **link members** - a symlink entry pointing outside the destination followed by a
      file written *through* that link escapes a name-only check entirely. Source
      archives do not need links in order to be analysed, so every link member is
      refused rather than sanitised.
    """
    dest_path = Path(dest).resolve()

    def _check_name(name: str) -> None:
        pure = PurePosixPath(name)
        if pure.is_absolute() or name.startswith("/") or (len(name) > 1 and name[1] == ":"):
            raise IngestError(f"archive member has an absolute path: {name}")
        if ".." in pure.parts:
            raise IngestError(f"archive member escapes destination: {name}")
        target = (dest_path / name).resolve()
        if target != dest_path and dest_path not in target.parents:
            raise IngestError(f"archive member escapes destination: {name}")

    if archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                _check_name(info.filename)
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise IngestError(
                        f"archive contains a link member, which is refused: {info.filename}"
                    )
            zf.extractall(dest)
    else:
        with tarfile.open(archive) as tf:
            members = tf.getmembers()
            for member in members:
                _check_name(member.name)
                if member.issym() or member.islnk():
                    raise IngestError(
                        f"archive contains a link member, which is refused: {member.name}"
                    )
                if member.isdev():
                    raise IngestError(
                        f"archive contains a device member, which is refused: {member.name}"
                    )
            # data filter (Python 3.12+) is a second, independent guard where available
            try:
                tf.extractall(dest, filter="data")
            except TypeError:        # pragma: no cover - Python < 3.12
                tf.extractall(dest)


# --------------------------------------------------------------------------- #
# gitignore
# --------------------------------------------------------------------------- #
class GitIgnore:
    """Minimal but practical .gitignore matcher (dir/, globs, negation)."""

    def __init__(self, root: Path):
        self.rules: List[Tuple[str, bool, bool]] = []
        for name in (".gitignore", ".veriforgeignore"):
            f = root / name
            if not f.exists():
                continue
            for raw in f.read_text(errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                negate = line.startswith("!")
                line = line.lstrip("!")
                dir_only = line.endswith("/")
                self.rules.append((line.rstrip("/").lstrip("/"), negate, dir_only))

    def ignored(self, rel: str, is_dir: bool) -> bool:
        decision = False
        parts = rel.split("/")
        for pattern, negate, dir_only in self.rules:
            if dir_only and not is_dir and pattern not in parts:
                continue
            hit = (
                fnmatch.fnmatch(rel, pattern)
                or fnmatch.fnmatch(parts[-1], pattern)
                or any(fnmatch.fnmatch(p, pattern) for p in parts)
            )
            if hit:
                decision = not negate
        return decision


def is_secret_like(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in SECRET_PATTERNS)


# --------------------------------------------------------------------------- #
# walk + analyse
# --------------------------------------------------------------------------- #
def walk_repo(root: str) -> Tuple[List[str], Dict[str, int]]:
    root_path = Path(root)
    ignore = GitIgnore(root_path)
    files: List[str] = []
    skipped = {"ignored": 0, "binary": 0, "secret_like": 0, "too_large": 0, "cap": 0}

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        dirnames[:] = [
            d for d in sorted(dirnames)
            if d not in HARD_EXCLUDE_DIRS
            and not ignore.ignored(f"{rel_dir}/{d}".lstrip("/"), True)
        ]
        for fname in sorted(filenames):
            rel = f"{rel_dir}/{fname}".lstrip("/")
            ext = Path(fname).suffix.lower()
            if is_secret_like(fname):
                skipped["secret_like"] += 1
                continue
            if ext in BINARY_EXTS:
                skipped["binary"] += 1
                continue
            if ignore.ignored(rel, False):
                skipped["ignored"] += 1
                continue
            try:
                size = (Path(dirpath) / fname).stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_BYTES:
                skipped["too_large"] += 1
                continue
            if len(files) >= MAX_FILES:
                skipped["cap"] += 1
                continue
            files.append(rel)
    return files, skipped


def _git_info(root: str) -> Tuple[Optional[str], bool]:
    try:
        commit = subprocess.run(
            ["git", "-C", root, "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=15,
        )
        if commit.returncode != 0:
            return None, False
        # Scope dirtiness to the ingested tree. A checkout can be dirty for reasons
        # that have nothing to do with the repository being analysed (VeriForge itself
        # writes run artefacts), and reporting that as "the source is dirty" would be
        # misleading provenance.
        dirty = subprocess.run(
            ["git", "-C", root, "status", "--porcelain", "--", "."],
            capture_output=True, text=True, timeout=20,
        )
        return commit.stdout.strip(), bool(dirty.stdout.strip())
    except Exception:
        return None, False


def _detect_frameworks(root: Path, files: List[str]) -> Tuple[List[str], Dict[str, List[str]]]:
    deps: Dict[str, List[str]] = {}
    blob = ""
    for manifest in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile",
                     "package.json", "go.mod", "pom.xml", "Gemfile", "build.gradle"):
        if manifest in files:
            text = (root / manifest).read_text(errors="replace")
            blob += text.lower()
            if manifest == "package.json":
                try:
                    pkg = json.loads(text)
                    deps["npm"] = sorted(
                        list(pkg.get("dependencies", {})) + list(pkg.get("devDependencies", {}))
                    )
                except Exception:
                    pass
            elif manifest == "requirements.txt":
                deps["pip"] = [
                    re.split(r"[<>=!~\[ ]", ln.strip())[0]
                    for ln in text.splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
            else:
                deps.setdefault(manifest, [])
    # also scan imports for frameworks that are present but unpinned
    for rel in files[:600]:
        if rel.endswith(".py"):
            try:
                blob += (root / rel).read_text(errors="replace")[:4000].lower()
            except OSError:
                pass
    frameworks = sorted({label for marker, label in FRAMEWORK_MARKERS.items() if marker in blob})
    return frameworks, deps


def _detect_tests(root: Path, files: List[str]) -> Tuple[Optional[str], List[str], List[str]]:
    test_files = [
        f for f in files
        if re.search(r"(^|/)(tests?|spec)(/|$)", f) or re.search(r"(test_.*|.*_test|.*\.spec|.*\.test)\.\w+$", f)
    ]
    if any(f.endswith(".py") for f in test_files) or "pytest.ini" in files:
        paths = sorted({f.split("/")[0] for f in test_files if f.endswith(".py")} or {"tests"})
        return "pytest", ["python3", "-m", "pytest"], paths
    if any(f.endswith((".js", ".ts", ".jsx", ".tsx")) for f in test_files):
        return "node", ["npm", "test"], sorted({f.split("/")[0] for f in test_files})
    return (None, [], []) if not test_files else ("unknown", [], sorted({f.split("/")[0] for f in test_files}))


def _detect_entrypoints(files: List[str]) -> List[str]:
    out = []
    candidates = ("app.py", "main.py", "manage.py", "wsgi.py", "asgi.py", "server.py",
                  "__main__.py", "index.js", "server.js", "main.go", "cli.py")
    for f in files:
        if f.split("/")[-1] in candidates:
            out.append(f)
    return sorted(out, key=lambda p: (p.count("/"), p))[:12]


def _conventions(root: Path, files: List[str], modules: List[ModuleInfo]) -> List[str]:
    conv = []
    if any(f in files for f in ("pytest.ini", "setup.cfg", "pyproject.toml")):
        conv.append("pytest configuration present at repository root")
    if any("from __future__ import annotations" in (root / m.path).read_text(errors="replace")[:400]
           for m in modules[:40] if (root / m.path).exists()):
        conv.append("modules use `from __future__ import annotations`")
    if any(m.path.endswith("models.py") for m in modules):
        conv.append("domain types live in models.py")
    if any("dataclass" in i for m in modules for i in m.imports):
        conv.append("dataclasses used for domain objects")
    if any(m.path.endswith(("api.py", "routes.py", "views.py")) for m in modules):
        conv.append("HTTP layer separated from services")
    return conv


def ingest(source: str, name: Optional[str] = None) -> RepoContext:
    """Build a compact RepoContext for `source` without executing any of its code."""
    root_str, _cleanup = resolve_source(source)
    root = Path(root_str)
    files, skipped = walk_repo(root_str)
    if not files:
        raise IngestError(f"no analysable files found under {root_str}")

    languages: Dict[str, int] = {}
    modules: List[ModuleInfo] = []
    routes = []
    hasher = hashlib.sha256()
    total_loc = 0

    for rel in files:
        ext = Path(rel).suffix.lower()
        lang = LANG_BY_EXT.get(ext)
        try:
            text = (root / rel).read_text(errors="replace")
        except OSError:
            continue
        hasher.update(rel.encode())
        hasher.update(hashlib.sha256(text.encode(errors="replace")).digest())
        loc = text.count("\n") + 1
        if lang:
            languages[lang] = languages.get(lang, 0) + loc
            total_loc += loc
        if ext == ".py":
            info = analyze_python_module(rel, text)
            modules.append(info)
            routes.extend([s for s in info.symbols if s.kind == "route"])
        elif lang:
            modules.append(ModuleInfo(
                path=rel, language=lang, loc=loc,
                sha256=hashlib.sha256(text.encode(errors="replace")).hexdigest(),
                is_test=bool(re.search(r"(^|/)(tests?|spec)(/|$)|(test_|_test|\.spec\.|\.test\.)", rel)),
            ))

    commit, dirty = _git_info(root_str)
    frameworks, deps = _detect_frameworks(root, files)
    test_framework, test_command, test_paths = _detect_tests(root, files)

    return RepoContext(
        root=root_str,
        name=name or root.name,
        content_hash=hasher.hexdigest(),
        git_commit=commit,
        git_dirty=dirty,
        languages=dict(sorted(languages.items(), key=lambda kv: -kv[1])),
        frameworks=frameworks,
        dependencies=deps,
        entrypoints=_detect_entrypoints(files),
        test_framework=test_framework,
        test_command=test_command,
        test_paths=test_paths,
        modules=modules,
        routes=[r for r in routes],
        conventions=_conventions(root, files, [m for m in modules if not m.is_test]),
        file_count=len(files),
        total_loc=total_loc,
        skipped=skipped,
    )
