"""Anchored patch engine."""
import pytest

from veriforge.models import PatchOp
from veriforge.patching import PatchError, apply_patch, dry_run, patch_stats, render_diff


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "m.py").write_text("def f():\n    return 1\n")
    return str(tmp_path)


def test_replace_once_applies(repo, tmp_path):
    apply_patch(repo, [PatchOp(op="replace_once", path="m.py",
                               old="return 1", new="return 2")])
    assert "return 2" in (tmp_path / "m.py").read_text()


def test_ambiguous_anchor_is_refused(repo, tmp_path):
    (tmp_path / "m.py").write_text("x = 1\nx = 1\n")
    ops = [PatchOp(op="replace_once", path="m.py", old="x = 1", new="x = 2")]
    assert dry_run(repo, ops)
    with pytest.raises(PatchError):
        apply_patch(repo, ops)


def test_missing_anchor_is_refused(repo):
    with pytest.raises(PatchError):
        apply_patch(repo, [PatchOp(op="replace_once", path="m.py",
                                   old="nope", new="x")])


def test_missing_file_is_refused(repo):
    with pytest.raises(PatchError):
        apply_patch(repo, [PatchOp(op="replace_once", path="gone.py",
                                   old="a", new="b")])


def test_create_then_edit_in_one_patch(repo, tmp_path):
    apply_patch(repo, [
        PatchOp(op="create", path="pkg/new.py", content="VALUE = 1\n"),
        PatchOp(op="replace_once", path="pkg/new.py", old="VALUE = 1", new="VALUE = 9"),
    ])
    assert (tmp_path / "pkg" / "new.py").read_text() == "VALUE = 9\n"


def test_create_over_existing_file_is_refused(repo):
    with pytest.raises(PatchError):
        apply_patch(repo, [PatchOp(op="create", path="m.py", content="x")])


def test_path_traversal_is_blocked(repo):
    with pytest.raises(PatchError):
        apply_patch(repo, [PatchOp(op="create", path="../escape.py", content="x")])


def test_nothing_is_written_when_one_op_fails(repo, tmp_path):
    before = (tmp_path / "m.py").read_text()
    with pytest.raises(PatchError):
        apply_patch(repo, [
            PatchOp(op="replace_once", path="m.py", old="return 1", new="return 7"),
            PatchOp(op="replace_once", path="m.py", old="absent", new="x"),
        ])
    assert (tmp_path / "m.py").read_text() == before


def test_render_diff_does_not_mutate(repo, tmp_path):
    before = (tmp_path / "m.py").read_text()
    diff = render_diff(repo, [PatchOp(op="replace_once", path="m.py",
                                      old="return 1", new="return 2")])
    assert "-    return 1" in diff and "+    return 2" in diff
    assert (tmp_path / "m.py").read_text() == before


def test_new_file_diff_carries_git_header(repo):
    diff = render_diff(repo, [PatchOp(op="create", path="n.py", content="a = 1\n")])
    assert "new file mode 100644" in diff
    assert "--- /dev/null" in diff


def test_patch_stats(repo):
    files, added, removed = patch_stats(repo, [
        PatchOp(op="replace_once", path="m.py", old="return 1", new="return 2"),
    ])
    assert (files, added, removed) == (1, 1, 1)
