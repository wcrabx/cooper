from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app

runner = CliRunner()


def setup_pkg(root: Path, app_name: str, version: str):
    paths = CooperPaths(root)
    paths.pkg_dir(app_name, version).mkdir(parents=True)
    return paths


# ---------------------------------------------------------------------------

def test_purge_app_not_found(cooper_root):
    result = runner.invoke(app, ["purge", "myapp"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_purge_whole_app_no_active_versions(cooper_root):
    """Purge entire app when no personas are active — no --force needed."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    # No .app_version set, no persona pins

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp"])

    assert result.exit_code == 0
    assert "purged app myapp" in result.output
    assert not paths.app_dir("myapp").exists()


def test_purge_whole_app_with_active_version_blocked(cooper_root):
    """Purge entire app is blocked if a persona is active."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("1.0.0")

    result = runner.invoke(app, ["purge", "myapp"])
    assert result.exit_code == 1
    assert "active" in result.output
    assert "--force" in result.output


def test_purge_whole_app_force(cooper_root):
    """--force removes app even with active personas."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("1.0.0")

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp", "--force"])

    assert result.exit_code == 0
    assert "purged app myapp" in result.output
    assert not paths.app_dir("myapp").exists()


def test_purge_incomplete_scaffold(cooper_root):
    """Purge cleans up a broken scaffold with no packages."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("badapp").mkdir(parents=True)
    # No packages — simulates failed ship

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "badapp"])

    assert result.exit_code == 0
    assert not paths.app_dir("badapp").exists()


def test_purge_not_installed(cooper_root):
    """App exists but specific version dir is absent."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    result = runner.invoke(app, ["purge", "myapp", "1.0.0"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_purge_whole_app_non_dir_in_packages(cooper_root):
    """Non-dir items in packages/ are skipped when checking active versions."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    # Put a stray file alongside the version dir
    (paths.packages_dir("myapp") / "README").write_text("stray")

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp"])

    assert result.exit_code == 0
    assert not paths.app_dir("myapp").exists()


def test_purge_active_app_level(cooper_root):
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("1.0.0")

    result = runner.invoke(app, ["purge", "myapp", "1.0.0"])
    assert result.exit_code == 1
    assert "active" in result.output
    assert "--force" in result.output


def test_purge_active_persona_level(cooper_root):
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    paths.persona_version_file("myapp", "SvcA").write_text("1.0.0")

    result = runner.invoke(app, ["purge", "myapp", "1.0.0"])
    assert result.exit_code == 1
    assert "SvcA" in result.output


def test_purge_force(cooper_root):
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("1.0.0")

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp", "1.0.0", "--force"])

    assert result.exit_code == 0
    assert "purged" in result.output
    assert not paths.pkg_dir("myapp", "1.0.0").exists()


def test_purge_inactive_version(cooper_root):
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("2.0.0")

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp", "1.0.0"])

    assert result.exit_code == 0
    assert "purged" in result.output
    assert not paths.pkg_dir("myapp", "1.0.0").exists()


def test_purge_non_dir_in_personas(cooper_root):
    """Non-dir items in personas_dir are skipped during purge check."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("2.0.0")
    paths.personas_dir("myapp").mkdir(parents=True)
    # Add a file (not dir) to personas_dir
    (paths.personas_dir("myapp") / "not_a_dir.txt").write_text("ignore")

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp", "1.0.0"])

    assert result.exit_code == 0
    assert "purged" in result.output


def test_purge_persona_different_version(cooper_root):
    """Persona pinned to different version doesn't block purge."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("2.0.0")
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    # SvcA is pinned to 2.0.0, not 1.0.0
    paths.persona_version_file("myapp", "SvcA").write_text("2.0.0")

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp", "1.0.0"])

    assert result.exit_code == 0
    assert "purged" in result.output


def test_purge_persona_no_version_file(cooper_root):
    """Persona without version file doesn't block purge."""
    paths = setup_pkg(cooper_root, "myapp", "1.0.0")
    paths.app_version_file("myapp").write_text("2.0.0")
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    # No persona version file

    with patch("cooper.barrel.subprocess.run", return_value=MagicMock(returncode=0)):
        result = runner.invoke(app, ["purge", "myapp", "1.0.0"])

    assert result.exit_code == 0
    assert "purged" in result.output
