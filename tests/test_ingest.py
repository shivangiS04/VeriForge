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


def test_archive_symlink_traversal_is_blocked(tmp_path):
    """A link member pointing outside, plus a file written through it, must be refused.

    A name-only check passes this archive: the escape happens at extraction time.
    """
    import tarfile
    outside = tmp_path / "OUTSIDE"
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_text("original\n")
    payload = tmp_path / "p.txt"
    payload.write_text("PWNED\n")
    evil = tmp_path / "evil.tar"
    with tarfile.open(evil, "w") as tf:
        link = tarfile.TarInfo("escape")
        link.type = tarfile.SYMTYPE
        link.linkname = str(outside)
        tf.addfile(link)
        tf.add(payload, arcname="escape/victim.txt")
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(IngestError, match="link member"):
        _safe_extract(evil, str(dest))
    assert victim.read_text() == "original\n"


def test_archive_absolute_member_is_blocked(tmp_path):
    import io
    import tarfile
    arc = tmp_path / "abs.tar"
    with tarfile.open(arc, "w") as tf:
        data = b"x\n"
        info = tarfile.TarInfo("/etc/vf_probe.txt")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    with pytest.raises(IngestError, match="absolute path"):
        _safe_extract(arc, str(tmp_path / "d"))


def test_zip_link_member_is_blocked(tmp_path):
    import zipfile
    arc = tmp_path / "evil.zip"
    with zipfile.ZipFile(arc, "w") as zf:
        info = zipfile.ZipInfo("escape")
        info.external_attr = 0xA1FF << 16          # S_IFLNK
        zf.writestr(info, "/tmp")
        zf.writestr("escape/victim.txt", "PWNED\n")
    with pytest.raises(IngestError, match="link member"):
        _safe_extract(arc, str(tmp_path / "d"))


def test_benign_archive_still_extracts(tmp_path):
    import tarfile
    src = tmp_path / "m.py"
    src.write_text("x = 1\n")
    arc = tmp_path / "ok.tar"
    with tarfile.open(arc, "w") as tf:
        tf.add(src, arcname="proj/m.py")
    dest = tmp_path / "dest"
    dest.mkdir()
    _safe_extract(arc, str(dest))
    assert (dest / "proj" / "m.py").read_text() == "x = 1\n"


def test_git_dirty_is_scoped_to_the_ingested_tree(ctx):
    """Unrelated changes elsewhere in the checkout must not mark the source dirty."""
    import subprocess
    inside = subprocess.run(
        ["git", "-C", ctx.root, "status", "--porcelain", "--", "."],
        capture_output=True, text=True,
    )
    assert ctx.git_dirty == bool(inside.stdout.strip())


def test_summary_is_json_serialisable(ctx):
    import json
    json.dumps(ctx.summary())
