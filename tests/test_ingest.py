"""Repository Intelligence Engine."""
import tempfile
from pathlib import Path

import pytest

from veriforge.ingest import GitIgnore, IngestError, _safe_extract, ingest, is_secret_like, walk_repo


def test_detects_language_and_framework(ctx):
    assert ctx.languages["Python"] > 500
    assert "Flask" in ctx.frameworks and "pytest" in ctx.frameworks


def test_finds_entrypoint_and_test_command(ctx):
    assert "shopcart/app.py" in ctx.entrypoints
    assert ctx.test_framework == "pytest"
    assert ctx.test_command == ["python3", "-m", "pytest"]


def test_extracts_symbols_and_routes(ctx):
    assert len(ctx.symbols()) > 40
    assert ctx.has_route("POST", "/api/carts/<cart_id>/checkout")
    assert ctx.has_route("GET", "/api/products")


def test_separates_tests_from_source(ctx):
    assert any(m.is_test for m in ctx.modules)
    assert all(not m.is_test for m in ctx.source_modules())


def test_infers_conventions(ctx):
    assert any("models.py" in c for c in ctx.conventions)


def test_content_hash_is_stable(ctx):
    assert ingest(ctx.root).content_hash == ctx.content_hash


def test_content_hash_changes_with_content(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "a.py").write_text("x = 1\n")
    first = ingest(str(repo)).content_hash
    (repo / "a.py").write_text("x = 2\n")
    assert ingest(str(repo)).content_hash != first


def test_secret_like_files_are_never_read():
    assert is_secret_like(".env")
    assert is_secret_like("id_rsa")
    assert is_secret_like("server.pem")
    assert not is_secret_like("settings.py")


def test_walk_excludes_secrets_and_vendor_dirs(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "m.py").write_text("y = 1\n")
    (tmp_path / ".env").write_text("SECRET=hunter2\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.js").write_text("//\n")
    files, skipped = walk_repo(str(tmp_path))
    assert "pkg/m.py" in files
    assert ".env" not in files
    assert not any(f.startswith("node_modules") for f in files)
    assert skipped["secret_like"] == 1


def test_gitignore_is_respected(tmp_path):
    (tmp_path / ".gitignore").write_text("build/\n*.log\n")
    (tmp_path / "keep.py").write_text("a = 1\n")
    (tmp_path / "noisy.log").write_text("x\n")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "out.py").write_text("b = 1\n")
    files, _ = walk_repo(str(tmp_path))
    assert "keep.py" in files
    assert "noisy.log" not in files
    assert "build/out.py" not in files


def test_gitignore_negation(tmp_path):
    (tmp_path / ".gitignore").write_text("*.py\n!keep.py\n")
    ig = GitIgnore(tmp_path)
    assert ig.ignored("drop.py", False)
    assert not ig.ignored("keep.py", False)


def test_unknown_source_is_rejected():
    with pytest.raises(IngestError):
        ingest("/definitely/not/a/path/xyz")


def test_archive_traversal_is_blocked(tmp_path):
    import tarfile
    evil = tmp_path / "evil.tar"
    payload = tmp_path / "p.txt"
    payload.write_text("x")
    with tarfile.open(evil, "w") as tf:
        tf.add(payload, arcname="../escaped.txt")
    with tempfile.TemporaryDirectory() as dest:
        with pytest.raises(IngestError):
            _safe_extract(evil, dest)


def test_summary_is_json_serialisable(ctx):
    import json
    json.dumps(ctx.summary())
