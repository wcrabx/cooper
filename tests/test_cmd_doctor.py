from pathlib import Path
from unittest.mock import MagicMock, patch
import os

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare, write_file_to_branch
from cooper.bake import bake

runner = CliRunner()


def setup_healthy_app(root: Path, app_name: str, persona: str, version: str = "1.0.0"):
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    init_bare(repo)
    write_file_to_branch(repo, "main", "base.props", b"x=1\n", "base")
    write_file_to_branch(repo, persona, "persona.props", b"y=2\n", "persona")
    paths.app_version_file(app_name).write_text(version)

    # Create pkg_dir (read-only)
    pkg_dir = paths.pkg_dir(app_name, version)
    pkg_dir.mkdir(parents=True)

    # Write baked props
    props = bake("x=1\n", "y=2\n", app_name, version, "abcdef")
    paths.app_properties(app_name, persona).write_text(props)

    # Set run_family
    paths.run_family_file(app_name).write_text("uv_runner")
    (paths.runners_dir / "uv_runner.sh").parent.mkdir(parents=True, exist_ok=True)
    (paths.runners_dir / "uv_runner.sh").write_text("#!/bin/bash\n")

    return paths


# ---------------------------------------------------------------------------

def test_doctor_healthy(cooper_root):
    setup_healthy_app(cooper_root, "myapp", "SvcA")
    with patch("os.access", return_value=False):  # Not writable = good
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0


def test_doctor_specific_app(cooper_root):
    setup_healthy_app(cooper_root, "myapp", "SvcA")
    with patch("os.access", return_value=False):
        result = runner.invoke(app, ["doctor", "myapp"])
    assert result.exit_code == 0
    assert "myapp" in result.output


def test_doctor_app_not_found(cooper_root):
    # Create the apps dir so doctor gets past the "no apps directory" check
    (cooper_root / "apps").mkdir(parents=True)
    result = runner.invoke(app, ["doctor", "noapp"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_doctor_no_apps_dir(cooper_root):
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "No apps found" in result.output
    assert "Get started" in result.output


def test_doctor_missing_config_git(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    paths.personas_dir("myapp").mkdir(parents=True)

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "✗" in result.output or "ship" in result.output


def test_doctor_missing_app_properties(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    # Ship base config so app.properties becomes required
    write_file_to_branch(
        repo, "main", "base.props", b"timeout=30\n", "init base config"
    )
    paths.app_version_file("myapp").write_text("1.0.0")
    pkg_dir = paths.pkg_dir("myapp", "1.0.0")
    pkg_dir.mkdir(parents=True)
    paths.run_family_file("myapp").write_text("uv_runner")
    (paths.runners_dir / "uv_runner.sh").parent.mkdir(parents=True, exist_ok=True)
    (paths.runners_dir / "uv_runner.sh").write_text("#!/bin/bash\n")

    with patch("os.access", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "activate" in result.output


def test_doctor_pkg_missing(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")
    # No pkg_dir created

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0


def test_doctor_pkg_is_writable(cooper_root):
    setup_healthy_app(cooper_root, "myapp", "SvcA")
    with patch("os.access", return_value=True):  # Writable = bad
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "chmod" in result.output or "✗" in result.output


def test_doctor_no_version_set(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    # No version file

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "activate" in result.output or "⚠" in result.output


def test_doctor_run_family_missing_runner(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.run_family_file("myapp").write_text("uv_runner")
    # Don't create the runner script

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "ship" in result.output or "✗" in result.output


def test_doctor_no_run_family(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    # No .run_family file

    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "ship" in result.output or "⚠" in result.output


def test_doctor_no_bake_header(cooper_root):
    paths = setup_healthy_app(cooper_root, "myapp", "SvcA")
    # Overwrite with no-header content
    paths.app_properties("myapp", "SvcA").write_text("x=1\n")

    with patch("os.access", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "✗" in result.output or "activate" in result.output


def test_doctor_fsck_fails(cooper_root):
    """When git fsck fails, show the ✗ row."""
    setup_healthy_app(cooper_root, "myapp", "SvcA")
    import cooper.commands.doctor as doc_mod

    orig_run = doc_mod.subprocess.run

    def mock_run(cmd, **kwargs):
        if "fsck" in cmd:
            return MagicMock(returncode=1)
        return orig_run(cmd, **kwargs)

    with patch.object(doc_mod.subprocess, "run", side_effect=mock_run):
        with patch("os.access", return_value=False):
            result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "fsck" in result.output
    assert "✗" in result.output


def test_doctor_non_dir_in_personas(cooper_root):
    """Non-directory entries in personas dir are skipped."""
    paths = setup_healthy_app(cooper_root, "myapp", "SvcA")
    # Add a file to personas dir
    (paths.personas_dir("myapp") / "not_a_dir.txt").write_text("ignore")

    with patch("os.access", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0


def test_doctor_persona_version_pin(cooper_root):
    """When persona has its own .app_version pin, doctor uses that."""
    paths = setup_healthy_app(cooper_root, "myapp", "SvcA")
    # Set persona-level pin
    paths.persona_version_file("myapp", "SvcA").write_text("1.0.0")

    with patch("os.access", return_value=False):
        result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
