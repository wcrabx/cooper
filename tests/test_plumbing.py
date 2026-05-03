"""
Tests for cooper/plumbing.py — uses real git in tmp directories.
"""
import subprocess
from pathlib import Path

import pytest

from cooper.plumbing import (
    branch_exists,
    create_branch_from,
    forward_revert,
    get_head_commit,
    get_log,
    get_tree_hash,
    init_bare,
    read_file_from_branch,
    write_file_to_branch,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "test.git"
    init_bare(repo)
    return repo


# ---------------------------------------------------------------------------
# init_bare
# ---------------------------------------------------------------------------

def test_init_bare_creates_repo(tmp_path):
    repo = tmp_path / "myrepo.git"
    init_bare(repo)
    assert (repo / "HEAD").exists()


def test_init_bare_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    orig = plumbing.subprocess.run

    def fail_run(cmd, **kwargs):
        if "init" in cmd:
            import subprocess as sp
            r = sp.CompletedProcess(cmd, 1, b"", b"init failed")
            return r
        return orig(cmd, **kwargs)

    monkeypatch.setattr(plumbing.subprocess, "run", fail_run)
    with pytest.raises(RuntimeError, match="git init --bare failed"):
        init_bare(tmp_path / "fail.git")


# ---------------------------------------------------------------------------
# branch_exists
# ---------------------------------------------------------------------------

def test_branch_exists_false(tmp_path):
    repo = make_repo(tmp_path)
    assert not branch_exists(repo, "main")


def test_branch_exists_true(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "test.txt", b"hello", "initial")
    assert branch_exists(repo, "main")


# ---------------------------------------------------------------------------
# write_file_to_branch / read_file_from_branch
# ---------------------------------------------------------------------------

def test_write_and_read(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "config.props", b"key=value", "add config")
    content = read_file_from_branch(repo, "main", "config.props")
    assert content == "key=value"


def test_write_updates_existing(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"v1", "first")
    write_file_to_branch(repo, "main", "f.txt", b"v2", "second")
    content = read_file_from_branch(repo, "main", "f.txt")
    assert content == "v2"


def test_read_returns_none_for_missing_file(tmp_path):
    repo = make_repo(tmp_path)
    result = read_file_from_branch(repo, "main", "no_such_file.txt")
    assert result is None


def test_read_returns_none_for_missing_branch(tmp_path):
    repo = make_repo(tmp_path)
    result = read_file_from_branch(repo, "nonexistent", "file.txt")
    assert result is None


# ---------------------------------------------------------------------------
# get_head_commit
# ---------------------------------------------------------------------------

def test_get_head_commit(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"x", "msg")
    commit = get_head_commit(repo, "main")
    assert len(commit) == 40
    assert all(c in "0123456789abcdef" for c in commit)


def test_get_head_commit_failure(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(RuntimeError, match="rev-parse failed"):
        get_head_commit(repo, "nonexistent")


# ---------------------------------------------------------------------------
# get_tree_hash
# ---------------------------------------------------------------------------

def test_get_tree_hash(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"y", "msg")
    tree = get_tree_hash(repo, "main")
    assert len(tree) == 40


def test_get_tree_hash_failure(tmp_path):
    repo = make_repo(tmp_path)
    with pytest.raises(RuntimeError, match="rev-parse tree failed"):
        get_tree_hash(repo, "nonexistent")


# ---------------------------------------------------------------------------
# create_branch_from
# ---------------------------------------------------------------------------

def test_create_branch_from_existing(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"data", "initial")
    create_branch_from(repo, "persona1", "main")
    assert branch_exists(repo, "persona1")
    # Both should point to same commit
    assert get_head_commit(repo, "persona1") == get_head_commit(repo, "main")


def test_create_branch_from_nonexistent_source(tmp_path):
    repo = make_repo(tmp_path)
    # Should be a no-op without error
    create_branch_from(repo, "newbranch", "nonexistent")
    assert not branch_exists(repo, "newbranch")


def test_create_branch_from_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"x", "init")

    orig_git = plumbing._git

    call_count = {"n": 0}

    def patched_git(r, args, **kwargs):
        if args[0] == "update-ref" and "newbranch" in str(args):
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"update-ref failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched_git)
    with pytest.raises(RuntimeError, match="update-ref failed"):
        create_branch_from(repo, "newbranch", "main")


# ---------------------------------------------------------------------------
# get_log
# ---------------------------------------------------------------------------

def test_get_log_empty_for_nonexistent_branch(tmp_path):
    repo = make_repo(tmp_path)
    entries = get_log(repo, "nobody")
    assert entries == []


def test_get_log_returns_entries(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "a.txt", b"1", "first commit")
    write_file_to_branch(repo, "main", "a.txt", b"2", "second commit")
    entries = get_log(repo, "main")
    assert len(entries) == 2
    assert entries[0]["message"] == "second commit"
    assert entries[1]["message"] == "first commit"
    assert "hash" in entries[0]
    assert "date" in entries[0]


# ---------------------------------------------------------------------------
# forward_revert
# ---------------------------------------------------------------------------

def test_forward_revert(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "cfg.txt", b"v1", "initial")
    write_file_to_branch(repo, "main", "cfg.txt", b"v2", "update")
    # Now revert: should bring back v1 content as a new commit
    forward_revert(repo, "main", "revert: restore")
    content = read_file_from_branch(repo, "main", "cfg.txt")
    assert content == "v1"
    # Should have 3 commits now
    entries = get_log(repo, "main")
    assert len(entries) == 3
    assert entries[0]["message"] == "revert: restore"


def test_forward_revert_failure_no_parent(tmp_path):
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"x", "only commit")
    with pytest.raises(RuntimeError):
        forward_revert(repo, "main", "should fail")


# ---------------------------------------------------------------------------
# write_file_to_branch tmp file cleanup
# ---------------------------------------------------------------------------

def test_write_file_cleans_up_tmp(tmp_path, monkeypatch):
    """Verify temp file is cleaned up even on error."""
    import cooper.plumbing as plumbing
    import tempfile, os

    created_files = []
    orig_ntf = tempfile.NamedTemporaryFile

    def tracking_ntf(**kwargs):
        f = orig_ntf(**kwargs)
        created_files.append(f.name)
        return f

    monkeypatch.setattr(tempfile, "NamedTemporaryFile", tracking_ntf)

    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "x.txt", b"data", "msg")
    # All temp files should be cleaned up
    for fpath in created_files:
        assert not os.path.exists(fpath)


# ---------------------------------------------------------------------------
# write_file_to_branch failure paths (mocked)
# ---------------------------------------------------------------------------

def test_write_file_hash_object_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "hash-object":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"hash failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="hash-object failed"):
        write_file_to_branch(repo, "main", "f.txt", b"x", "msg")


def test_write_file_read_tree_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    # First write so branch exists
    write_file_to_branch(repo, "main", "f.txt", b"existing", "init")

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "read-tree":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"read-tree failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="read-tree failed"):
        write_file_to_branch(repo, "main", "f.txt", b"new", "update")


def test_write_file_update_index_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "update-index":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"update-index failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="update-index failed"):
        write_file_to_branch(repo, "main", "f.txt", b"x", "msg")


def test_write_file_write_tree_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "write-tree":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"write-tree failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="write-tree failed"):
        write_file_to_branch(repo, "main", "f.txt", b"x", "msg")


def test_write_file_commit_tree_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "commit-tree":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"commit-tree failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="commit-tree failed"):
        write_file_to_branch(repo, "main", "f.txt", b"x", "msg")


def test_write_file_update_ref_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "update-ref" and "main" in str(args):
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"update-ref failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="update-ref failed"):
        write_file_to_branch(repo, "main", "f.txt", b"x", "msg")


# ---------------------------------------------------------------------------
# get_log failure path
# ---------------------------------------------------------------------------

def test_get_log_git_fails(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"x", "init")

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "log":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"log failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    entries = get_log(repo, "main")
    assert entries == []


def test_get_log_malformed_line(tmp_path, monkeypatch):
    """Lines with fewer than 3 pipe-separated parts are skipped."""
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"x", "init")

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "log":
            import subprocess as sp
            # Return a malformed line with only 2 parts
            return sp.CompletedProcess(args, 0, b"abc|date_only", b"")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    entries = get_log(repo, "main")
    assert entries == []


# ---------------------------------------------------------------------------
# forward_revert failure paths
# ---------------------------------------------------------------------------

def test_forward_revert_commit_tree_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"v1", "first")
    write_file_to_branch(repo, "main", "f.txt", b"v2", "second")

    orig_git = plumbing._git

    def patched(r, args, **kwargs):
        if args[0] == "commit-tree":
            import subprocess as sp
            return sp.CompletedProcess(args, 1, b"", b"commit-tree failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="commit-tree failed"):
        forward_revert(repo, "main", "should fail")


def test_forward_revert_update_ref_failure(tmp_path, monkeypatch):
    import cooper.plumbing as plumbing
    repo = make_repo(tmp_path)
    write_file_to_branch(repo, "main", "f.txt", b"v1", "first")
    write_file_to_branch(repo, "main", "f.txt", b"v2", "second")

    orig_git = plumbing._git
    call_count = {"n": 0}

    def patched(r, args, **kwargs):
        if args[0] == "update-ref":
            call_count["n"] += 1
            if call_count["n"] >= 1:
                import subprocess as sp
                return sp.CompletedProcess(args, 1, b"", b"update-ref failed")
        return orig_git(r, args, **kwargs)

    monkeypatch.setattr(plumbing, "_git", patched)
    with pytest.raises(RuntimeError, match="update-ref failed"):
        forward_revert(repo, "main", "should fail")
