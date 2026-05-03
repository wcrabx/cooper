from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from cooper.main import app
from cooper.config import CooperPaths
from cooper.plumbing import init_bare, write_file_to_branch

runner = CliRunner()


# ---------------------------------------------------------------------------
# ship: no version, no config → error
# ---------------------------------------------------------------------------

def test_ship_no_args(cooper_root):
    result = runner.invoke(app, ["ship", "myapp"])
    assert result.exit_code == 1
    assert "provide a version or --config" in result.output


# ---------------------------------------------------------------------------
# ship: code + optional config
# ---------------------------------------------------------------------------

def test_ship_with_version(cooper_root, tmp_path):
    config_file = tmp_path / "base.props"
    config_file.write_text("key=value\n")

    with patch("cooper.barrel.subprocess.run") as mock_run:
        def fake_run(cmd, capture_output=False, env=None, **kwargs):
            if cmd[0] == "uv":
                if "venv" in cmd:
                    # uv venv command — create the .venv directory
                    paths = CooperPaths(cooper_root)
                    pkg_dir = paths.pkg_dir("myapp", "1.0.0")
                    pkg_dir.mkdir(parents=True, exist_ok=True)
                    (pkg_dir / ".venv").mkdir(exist_ok=True)
                    return MagicMock(returncode=0, stderr=b"")
                elif "pip" in cmd:
                    # uv pip install — just succeed
                    return MagicMock(returncode=0, stderr=b"")
            if "compileall" in str(cmd):
                return MagicMock(returncode=0, stderr=b"")
            if "chmod" in str(cmd[0]):
                return MagicMock(returncode=0)
            return MagicMock(returncode=0, stderr=b"")

        mock_run.side_effect = fake_run
        result = runner.invoke(
            app,
            ["ship", "myapp", "1.0.0", "--config", str(config_file)],
        )

    assert result.exit_code == 0
    assert "shipped" in result.output


def test_ship_with_version_no_config(cooper_root):
    with patch("cooper.barrel.subprocess.run") as mock_run:
        def fake_run(cmd, capture_output=False, env=None, **kwargs):
            if cmd[0] == "uv":
                if "venv" in cmd:
                    paths = CooperPaths(cooper_root)
                    pkg_dir = paths.pkg_dir("myapp", "1.0.0")
                    pkg_dir.mkdir(parents=True, exist_ok=True)
                    (pkg_dir / ".venv").mkdir(exist_ok=True)
                    return MagicMock(returncode=0, stderr=b"")
                elif "pip" in cmd:
                    return MagicMock(returncode=0, stderr=b"")
            if "compileall" in str(cmd):
                return MagicMock(returncode=0, stderr=b"")
            if "chmod" in str(cmd[0]):
                return MagicMock(returncode=0)
            return MagicMock(returncode=0, stderr=b"")

        mock_run.side_effect = fake_run
        result = runner.invoke(app, ["ship", "myapp", "1.0.0"])

    assert result.exit_code == 0
    assert "shipped" in result.output


def test_ship_version_already_shipped(cooper_root):
    paths = CooperPaths(cooper_root)
    pkg_dir = paths.pkg_dir("myapp", "1.0.0")
    pkg_dir.mkdir(parents=True)

    result = runner.invoke(app, ["ship", "myapp", "1.0.0"])
    assert result.exit_code == 1
    assert "already shipped" in result.output


# ---------------------------------------------------------------------------
# ship: persona config update (app/persona form)
# ---------------------------------------------------------------------------

def test_ship_persona_config(cooper_root, tmp_path):
    paths = CooperPaths(cooper_root)
    # Set up app structure
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")

    config_file = tmp_path / "persona.props"
    config_file.write_text("env=prod\n")

    result = runner.invoke(
        app,
        ["ship", "myapp/SvcA", "--config", str(config_file)],
    )
    assert result.exit_code == 0
    assert "updated config" in result.output


def test_ship_persona_no_config_option(cooper_root, tmp_path):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)

    result = runner.invoke(app, ["ship", "myapp/SvcA"])
    assert result.exit_code == 1
    assert "--config is required" in result.output


def test_ship_persona_app_not_found(cooper_root, tmp_path):
    config_file = tmp_path / "p.props"
    config_file.write_text("x=1\n")
    result = runner.invoke(
        app, ["ship", "noapp/SvcA", "--config", str(config_file)]
    )
    assert result.exit_code == 1
    assert "not found" in result.output


# ---------------------------------------------------------------------------
# ship: base config only (no version)
# ---------------------------------------------------------------------------

def test_ship_base_config_only(cooper_root, tmp_path):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    paths.personas_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")

    # Add a persona
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)

    config_file = tmp_path / "base.props"
    config_file.write_text("timeout=30\n")

    result = runner.invoke(
        app, ["ship", "myapp", "--config", str(config_file)]
    )
    assert result.exit_code == 0
    assert "updated base config" in result.output


def test_ship_base_config_app_not_found(cooper_root, tmp_path):
    config_file = tmp_path / "base.props"
    config_file.write_text("x=1\n")
    result = runner.invoke(
        app, ["ship", "noapp", "--config", str(config_file)]
    )
    assert result.exit_code == 1
    assert "not found" in result.output


def test_ship_base_config_persona_no_version(cooper_root, tmp_path):
    """Persona without version file uses 'unknown' for baking."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)

    config_file = tmp_path / "base.props"
    config_file.write_text("x=1\n")

    result = runner.invoke(
        app, ["ship", "myapp", "--config", str(config_file)]
    )
    assert result.exit_code == 0


def test_ship_base_config_no_personas_dir(cooper_root, tmp_path):
    """App without personas dir — rebaked=0."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    # Don't create personas_dir

    config_file = tmp_path / "base.props"
    config_file.write_text("x=1\n")

    result = runner.invoke(
        app, ["ship", "myapp", "--config", str(config_file)]
    )
    assert result.exit_code == 0
    assert "re-baked 0" in result.output


def test_ship_base_config_non_dir_in_personas(cooper_root, tmp_path):
    """Non-directory items in personas_dir are skipped during re-bake."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.personas_dir("myapp").mkdir(parents=True)
    # Add a file to personas_dir
    (paths.personas_dir("myapp") / "not_a_dir.txt").write_text("ignore")
    paths.app_version_file("myapp").write_text("1.0.0")

    config_file = tmp_path / "base.props"
    config_file.write_text("x=1\n")

    result = runner.invoke(
        app, ["ship", "myapp", "--config", str(config_file)]
    )
    assert result.exit_code == 0


def test_ship_persona_config_persona_version_pin(cooper_root, tmp_path):
    """Ship persona config when persona is pinned to a version."""
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.persona_version_file("myapp", "SvcA").write_text("2.0.0")

    config_file = tmp_path / "persona.props"
    config_file.write_text("env=prod\n")

    result = runner.invoke(
        app,
        ["ship", "myapp/SvcA", "--config", str(config_file)],
    )
    assert result.exit_code == 0


def test_ship_base_config_persona_version_pin(cooper_root, tmp_path):
    """Persona with persona pin uses that version during re-bake."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    paths.persona_version_file("myapp", "SvcA").write_text("3.0.0")

    config_file = tmp_path / "base.props"
    config_file.write_text("x=1\n")

    result = runner.invoke(
        app, ["ship", "myapp", "--config", str(config_file)]
    )
    assert result.exit_code == 0


def test_ship_persona_config_no_version(cooper_root, tmp_path):
    """Ship persona config when no version is set — uses 'unknown'."""
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    # No version files at all

    config_file = tmp_path / "persona.props"
    config_file.write_text("env=staging\n")

    result = runner.invoke(
        app,
        ["ship", "myapp/SvcA", "--config", str(config_file)],
    )
    assert result.exit_code == 0


def test_ship_uv_failure_rolls_back_fresh_scaffold(cooper_root):
    """If uv fails on a first-time ship, the newly created scaffold is removed."""
    paths = CooperPaths(cooper_root)
    assert not paths.app_dir("newapp").exists()

    with patch("cooper.barrel.subprocess.run") as mock_run:
        def fake_run(cmd, **kwargs):
            if cmd[0] == "uv":
                return MagicMock(returncode=1, stderr=b"package not found")
            return MagicMock(returncode=0, stderr=b"")
        mock_run.side_effect = fake_run
        result = runner.invoke(app, ["ship", "newapp", "1.0.0"])

    assert result.exit_code == 1
    assert not paths.app_dir("newapp").exists()


def test_ship_uv_failure_preserves_existing_scaffold(cooper_root):
    """If uv fails on a re-ship, the existing scaffold is kept."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    init_bare(paths.config_git("myapp"))

    with patch("cooper.barrel.subprocess.run") as mock_run:
        def fake_run(cmd, **kwargs):
            if cmd[0] == "uv":
                return MagicMock(returncode=1, stderr=b"package not found")
            return MagicMock(returncode=0, stderr=b"")
        mock_run.side_effect = fake_run
        result = runner.invoke(app, ["ship", "myapp", "1.0.0"])

    assert result.exit_code == 1
    assert paths.app_dir("myapp").exists()
    assert paths.config_git("myapp").exists()


def test_ship_version_repo_already_exists(cooper_root):
    """Ship when .config.git already exists — skip init_bare."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)

    with patch("cooper.barrel.subprocess.run") as mock_run:
        def fake_run(cmd, capture_output=False, env=None, **kwargs):
            if cmd[0] == "uv":
                if "venv" in cmd:
                    pkg_dir = paths.pkg_dir("myapp", "1.0.0")
                    pkg_dir.mkdir(parents=True, exist_ok=True)
                    (pkg_dir / ".venv").mkdir(exist_ok=True)
                    return MagicMock(returncode=0, stderr=b"")
                elif "pip" in cmd:
                    return MagicMock(returncode=0, stderr=b"")
            if "compileall" in str(cmd):
                return MagicMock(returncode=0, stderr=b"")
            if "chmod" in str(cmd[0]):
                return MagicMock(returncode=0)
            return MagicMock(returncode=0, stderr=b"")

        mock_run.side_effect = fake_run
        result = runner.invoke(app, ["ship", "myapp", "1.0.0"])

    assert result.exit_code == 0
