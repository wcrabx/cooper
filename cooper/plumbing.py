import os
import subprocess
import tempfile
from pathlib import Path


def _git(repo: Path, args: list[str], extra_env: dict | None = None, input: bytes | None = None) -> subprocess.CompletedProcess:
    """Run a git command with --git-dir set to repo."""
    env = {**os.environ}
    if extra_env:
        env.update(extra_env)
    cmd = ["git", f"--git-dir={repo}"] + args
    result = subprocess.run(
        cmd,
        capture_output=True,
        input=input,
        env=env,
    )
    return result


def init_bare(repo_path: Path) -> None:
    """Initialize a bare git repository at repo_path."""
    result = subprocess.run(
        ["git", "init", "--bare", str(repo_path)],
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git init --bare failed: {result.stderr.decode()}")


def branch_exists(repo: Path, branch: str) -> bool:
    """Check if refs/heads/{branch} exists in the bare repo."""
    result = _git(repo, ["rev-parse", "--verify", f"refs/heads/{branch}"])
    return result.returncode == 0


def get_head_commit(repo: Path, branch: str) -> str:
    """Get the commit hash for refs/heads/{branch}."""
    result = _git(repo, ["rev-parse", f"refs/heads/{branch}"])
    if result.returncode != 0:
        raise RuntimeError(f"rev-parse failed: {result.stderr.decode()}")
    return result.stdout.decode().strip()


def get_tree_hash(repo: Path, branch: str) -> str:
    """Get the tree hash for refs/heads/{branch}^{tree}."""
    result = _git(repo, ["rev-parse", f"refs/heads/{branch}^{{tree}}"])
    if result.returncode != 0:
        raise RuntimeError(f"rev-parse tree failed: {result.stderr.decode()}")
    return result.stdout.decode().strip()


def write_file_to_branch(
    repo: Path,
    branch: str,
    filename: str,
    content: bytes,
    message: str,
) -> None:
    """Write a file to a branch in the bare repo using git plumbing."""
    # 1. Hash the object
    result = _git(repo, ["hash-object", "-w", "--stdin"], input=content)
    if result.returncode != 0:
        raise RuntimeError(f"hash-object failed: {result.stderr.decode()}")
    blob_hash = result.stdout.decode().strip()

    # 2. Get a unique path for the temp index file (delete the empty file so git
    #    can create a fresh index from scratch when no read-tree is needed).
    tmp = tempfile.NamedTemporaryFile(delete=False)
    tmp_path = tmp.name
    tmp.close()
    os.unlink(tmp_path)  # Remove the 0-byte placeholder; git will create it

    try:
        index_env = {"GIT_INDEX_FILE": tmp_path}

        # 3. Read existing tree if branch exists
        if branch_exists(repo, branch):
            result = _git(
                repo,
                ["read-tree", f"refs/heads/{branch}"],
                extra_env=index_env,
            )
            if result.returncode != 0:
                raise RuntimeError(f"read-tree failed: {result.stderr.decode()}")

        # 4. Update the index with our new file
        result = _git(
            repo,
            ["update-index", "--add", "--cacheinfo", f"100644,{blob_hash},{filename}"],
            extra_env=index_env,
        )
        if result.returncode != 0:
            raise RuntimeError(f"update-index failed: {result.stderr.decode()}")

        # 5. Write the tree
        result = _git(repo, ["write-tree"], extra_env=index_env)
        if result.returncode != 0:
            raise RuntimeError(f"write-tree failed: {result.stderr.decode()}")
        tree_hash = result.stdout.decode().strip()

        # 6. Build commit-tree args
        commit_args = ["commit-tree", tree_hash, "-m", message]
        if branch_exists(repo, branch):
            parent = get_head_commit(repo, branch)
            commit_args += ["-p", parent]

        # 7. Set author/committer env
        author_env = {
            "GIT_AUTHOR_NAME": "Cooper",
            "GIT_AUTHOR_EMAIL": "cooper@localhost",
            "GIT_COMMITTER_NAME": "Cooper",
            "GIT_COMMITTER_EMAIL": "cooper@localhost",
        }

        result = _git(repo, commit_args, extra_env=author_env)
        if result.returncode != 0:
            raise RuntimeError(f"commit-tree failed: {result.stderr.decode()}")
        commit_hash = result.stdout.decode().strip()

        # 8. Update the ref
        result = _git(repo, ["update-ref", f"refs/heads/{branch}", commit_hash])
        if result.returncode != 0:
            raise RuntimeError(f"update-ref failed: {result.stderr.decode()}")

    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def read_file_from_branch(repo: Path, branch: str, filename: str) -> str | None:
    """Read a file from a branch in the bare repo. Returns None if not found."""
    result = _git(repo, ["cat-file", "blob", f"refs/heads/{branch}:{filename}"])
    if result.returncode != 0:
        return None
    return result.stdout.decode()


def create_branch_from(repo: Path, new_branch: str, from_branch: str) -> None:
    """
    Create new_branch pointing to the same commit as from_branch.
    If from_branch doesn't exist, this is a no-op (branch will be created on first write).
    """
    if not branch_exists(repo, from_branch):
        return
    commit = get_head_commit(repo, from_branch)
    result = _git(repo, ["update-ref", f"refs/heads/{new_branch}", commit])
    if result.returncode != 0:
        raise RuntimeError(f"update-ref failed: {result.stderr.decode()}")


def get_log(repo: Path, branch: str) -> list[dict]:
    """
    Get commit log for a branch.
    Returns list of {"hash": str, "date": str, "message": str}.
    Returns [] if branch doesn't exist.
    """
    if not branch_exists(repo, branch):
        return []
    result = _git(
        repo,
        ["log", "--format=%H|%ai|%s", f"refs/heads/{branch}"],
    )
    if result.returncode != 0:
        return []
    lines = result.stdout.decode().strip().splitlines()
    entries = []
    for line in lines:
        parts = line.split("|", 2)
        if len(parts) == 3:
            entries.append({"hash": parts[0], "date": parts[1], "message": parts[2]})
    return entries


def forward_revert(repo: Path, branch: str, message: str) -> None:
    """
    Create a new commit that restores the tree from HEAD~1 (a forward revert).
    """
    # 1. Get the tree hash from HEAD~1
    result = _git(repo, ["rev-parse", f"refs/heads/{branch}~1^{{tree}}"])
    if result.returncode != 0:
        raise RuntimeError(f"rev-parse HEAD~1 tree failed: {result.stderr.decode()}")
    old_tree = result.stdout.decode().strip()

    # 2. Get current HEAD as parent
    parent = get_head_commit(repo, branch)

    # 3. Create new commit pointing to old tree with current HEAD as parent
    author_env = {
        "GIT_AUTHOR_NAME": "Cooper",
        "GIT_AUTHOR_EMAIL": "cooper@localhost",
        "GIT_COMMITTER_NAME": "Cooper",
        "GIT_COMMITTER_EMAIL": "cooper@localhost",
    }
    result = _git(
        repo,
        ["commit-tree", old_tree, "-m", message, "-p", parent],
        extra_env=author_env,
    )
    if result.returncode != 0:
        raise RuntimeError(f"commit-tree failed: {result.stderr.decode()}")
    commit_hash = result.stdout.decode().strip()

    # 4. Update the ref
    result = _git(repo, ["update-ref", f"refs/heads/{branch}", commit_hash])
    if result.returncode != 0:
        raise RuntimeError(f"update-ref failed: {result.stderr.decode()}")
