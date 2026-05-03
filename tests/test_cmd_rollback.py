from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare, write_file_to_branch

runner = CliRunner()


def setup_app(root: Path, app_name: str, persona: str, versions: list[str], active: str):
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    init_bare(repo)
    # Create package dirs
    for v in versions:
        paths.pkg_dir(app_name, v).mkdir(parents=True)
    paths.app_version_file(app_name).write_text(active)
    return paths


# ---------------------------------------------------------------------------
# Invalid axis
# ---------------------------------------------------------------------------

def test_rollback_invalid_axis(cooper_root):
    result = runner.invoke(app, ["rollback", "myapp/SvcA", "invalid"])
    assert result.exit_code == 1
    assert "code" in result.output or "config" in result.output


# ---------------------------------------------------------------------------
# Code rollback
# ---------------------------------------------------------------------------

def test_rollback_code_success(cooper_root):
    setup_app(cooper_root, "myapp", "SvcA", ["1.0.0", "2.0.0"], "2.0.0")
    result = runner.invoke(app, ["rollback", "myapp/SvcA", "code"])
    assert result.exit_code == 0
    assert "1.0.0" in result.output

    paths = CooperPaths(cooper_root)
    ver = paths.app_version_file("myapp").read_text().strip()
    assert ver == "1.0.0"


def test_rollback_code_no_previous(cooper_root):
    setup_app(cooper_root, "myapp", "SvcA", ["1.0.0"], "1.0.0")
    result = runner.invoke(app, ["rollback", "myapp/SvcA", "code"])
    assert result.exit_code == 1
    assert "no previous version" in result.output


def test_rollback_code_no_packages(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")

    result = runner.invoke(app, ["rollback", "myapp/SvcA", "code"])
    assert result.exit_code == 1
    assert "no packages" in result.output


def test_rollback_code_current_not_in_packages(cooper_root):
    setup_app(cooper_root, "myapp", "SvcA", ["1.0.0", "2.0.0"], "3.0.0")
    result = runner.invoke(app, ["rollback", "myapp/SvcA", "code"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_rollback_code_already_oldest(cooper_root):
    setup_app(cooper_root, "myapp", "SvcA", ["1.0.0", "2.0.0"], "1.0.0")
    result = runner.invoke(app, ["rollback", "myapp/SvcA", "code"])
    assert result.exit_code == 1
    assert "oldest" in result.output or "no previous version" in result.output


def test_rollback_code_persona_pinned(cooper_root):
    paths = setup_app(cooper_root, "myapp", "SvcA", ["1.0.0", "2.0.0"], "2.0.0")
    # Pin persona
    paths.persona_version_file("myapp", "SvcA").write_text("2.0.0")

    result = runner.invoke(app, ["rollback", "myapp/SvcA", "code"])
    assert result.exit_code == 0
    # Should update persona version file
    assert paths.persona_version_file("myapp", "SvcA").read_text().strip() == "1.0.0"


# ---------------------------------------------------------------------------
# Config rollback
# ---------------------------------------------------------------------------

def test_rollback_config_success(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")

    write_file_to_branch(repo, "SvcA", "persona.props", b"env=dev\n", "initial")
    write_file_to_branch(repo, "SvcA", "persona.props", b"env=prod\n", "update")

    result = runner.invoke(app, ["rollback", "myapp/SvcA", "config"])
    assert result.exit_code == 0
    assert "rolled back" in result.output


def test_rollback_config_no_repo(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    paths.app_version_file("myapp").write_text("1.0.0")

    result = runner.invoke(app, ["rollback", "myapp/SvcA", "config"])
    assert result.exit_code == 1
    assert "no config repo" in result.output


def test_rollback_config_not_enough_commits(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")
    write_file_to_branch(repo, "SvcA", "persona.props", b"env=dev\n", "only commit")

    result = runner.invoke(app, ["rollback", "myapp/SvcA", "config"])
    assert result.exit_code == 1
    assert "no previous config" in result.output


def test_rollback_address_not_found(cooper_root):
    result = runner.invoke(app, ["rollback", "noapp/SvcA", "code"])
    assert result.exit_code == 1
