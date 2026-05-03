from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare, write_file_to_branch

runner = CliRunner()


def setup(root: Path, app_name: str, persona: str) -> CooperPaths:
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    init_bare(repo)
    return paths


# ---------------------------------------------------------------------------

def test_log_with_commits(cooper_root):
    paths = setup(cooper_root, "myapp", "SvcA")
    repo = paths.config_git("myapp")
    write_file_to_branch(repo, "SvcA", "persona.props", b"env=dev\n", "first commit")
    write_file_to_branch(repo, "SvcA", "persona.props", b"env=prod\n", "second commit")

    result = runner.invoke(app, ["log", "myapp/SvcA"])
    assert result.exit_code == 0
    assert "second commit" in result.output
    assert "first commit" in result.output


def test_log_no_history(cooper_root):
    setup(cooper_root, "myapp", "SvcA")
    result = runner.invoke(app, ["log", "myapp/SvcA"])
    assert result.exit_code == 0
    assert "no config history" in result.output


def test_log_persona_not_found(cooper_root):
    result = runner.invoke(app, ["log", "myapp/Ghost"])
    assert result.exit_code == 1
