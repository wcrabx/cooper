from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare, read_file_from_branch

runner = CliRunner()


def setup_app(root: Path, app_name: str) -> Path:
    paths = CooperPaths(root)
    paths.app_dir(app_name).mkdir(parents=True)
    paths.personas_dir(app_name).mkdir(parents=True)
    repo = paths.config_git(app_name)
    init_bare(repo)
    return paths.personas_dir(app_name)


# ---------------------------------------------------------------------------

def test_onboard_basic(cooper_root):
    setup_app(cooper_root, "myapp")
    result = runner.invoke(app, ["onboard", "myapp", "SvcA"])
    assert result.exit_code == 0
    assert "onboarded" in result.output

    paths = CooperPaths(cooper_root)
    assert paths.persona_dir("myapp", "SvcA").exists()


def test_onboard_with_config(cooper_root, tmp_path):
    setup_app(cooper_root, "myapp")
    config_file = tmp_path / "persona.props"
    config_file.write_text("env=staging\n")

    result = runner.invoke(
        app, ["onboard", "myapp", "SvcA", "--config", str(config_file)]
    )
    assert result.exit_code == 0

    paths = CooperPaths(cooper_root)
    repo = paths.config_git("myapp")
    content = read_file_from_branch(repo, "SvcA", "persona.props")
    assert content == "env=staging\n"


def test_onboard_app_not_found(cooper_root):
    result = runner.invoke(app, ["onboard", "noapp", "SvcA"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_onboard_persona_already_exists(cooper_root):
    paths = CooperPaths(cooper_root)
    setup_app(cooper_root, "myapp")
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)

    result = runner.invoke(app, ["onboard", "myapp", "SvcA"])
    assert result.exit_code == 1
    assert "already exists" in result.output
