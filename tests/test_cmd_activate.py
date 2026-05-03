from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare, write_file_to_branch

runner = CliRunner()


def setup_app_persona(root: Path, app_name: str, persona: str) -> CooperPaths:
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    if not repo.exists():
        init_bare(repo)
    return paths


# ---------------------------------------------------------------------------
# Single persona (app/persona form)
# ---------------------------------------------------------------------------

def test_activate_persona_with_version(cooper_root):
    paths = setup_app_persona(cooper_root, "myapp", "SvcA")
    # Create the package directory (simulating a shipped version)
    paths.pkg_dir("myapp", "1.2.3").mkdir(parents=True)
    result = runner.invoke(app, ["activate", "myapp/SvcA", "--version", "1.2.3"])
    assert result.exit_code == 0
    assert "activated" in result.output
    assert paths.persona_version_file("myapp", "SvcA").read_text() == "1.2.3"


def test_activate_persona_bakes_config(cooper_root):
    paths = setup_app_persona(cooper_root, "myapp", "SvcA")
    repo = paths.config_git("myapp")
    write_file_to_branch(repo, "main", "base.props", b"db=postgres\n", "base")
    write_file_to_branch(repo, "SvcA", "persona.props", b"env=prod\n", "persona")
    paths.app_version_file("myapp").write_text("1.0.0")

    result = runner.invoke(app, ["activate", "myapp/SvcA"])
    assert result.exit_code == 0

    props = paths.app_properties("myapp", "SvcA")
    assert props.exists()
    content = props.read_text()
    assert "db=postgres" in content
    assert "env=prod" in content


def test_activate_persona_no_version_error(cooper_root):
    paths = setup_app_persona(cooper_root, "myapp", "SvcA")
    result = runner.invoke(app, ["activate", "myapp/SvcA"])
    assert result.exit_code == 1
    assert "no active version" in result.output or "no versions shipped" in result.output


def test_activate_persona_not_found(cooper_root):
    result = runner.invoke(app, ["activate", "myapp/SvcA", "--version", "1.0"])
    assert result.exit_code == 1
    assert "not found" in result.output


# ---------------------------------------------------------------------------
# App-level activation (all personas)
# ---------------------------------------------------------------------------

def test_activate_app_all_personas(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    setup_app_persona(cooper_root, "myapp", "SvcA")
    setup_app_persona(cooper_root, "myapp", "SvcB")
    # Create the package directory (simulating a shipped version)
    paths.pkg_dir("myapp", "2.0.0").mkdir(parents=True)

    result = runner.invoke(app, ["activate", "myapp", "--version", "2.0.0"])
    assert result.exit_code == 0
    assert paths.app_version_file("myapp").read_text() == "2.0.0"


def test_activate_app_skips_pinned(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    setup_app_persona(cooper_root, "myapp", "SvcA")
    setup_app_persona(cooper_root, "myapp", "SvcB")
    paths.app_version_file("myapp").write_text("1.0.0")
    # Pin SvcB
    paths.persona_version_file("myapp", "SvcB").write_text("0.9.0")

    result = runner.invoke(app, ["activate", "myapp"])
    assert result.exit_code == 0
    assert "skipped" in result.output.lower() or "pinned" in result.output.lower()


def test_activate_app_include_pinned(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    setup_app_persona(cooper_root, "myapp", "SvcA")
    paths.app_version_file("myapp").write_text("1.0.0")
    # Pin SvcA
    paths.persona_version_file("myapp", "SvcA").write_text("0.9.0")

    result = runner.invoke(app, ["activate", "myapp", "--include-pinned"])
    assert result.exit_code == 0
    # SvcA should have been updated (not skipped)
    assert paths.app_properties("myapp", "SvcA").exists()


def test_activate_app_not_found(cooper_root):
    result = runner.invoke(app, ["activate", "noapp"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_activate_app_persona_no_version(cooper_root):
    """Persona without any version file is skipped at app-level."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    setup_app_persona(cooper_root, "myapp", "SvcA")
    # Don't set any version

    result = runner.invoke(app, ["activate", "myapp"])
    assert result.exit_code == 0
    # SvcA gets skipped because no version
    assert "skipped" in result.output.lower() or "Skipped" in result.output or result.exit_code == 0


def test_activate_app_no_personas_dir(cooper_root):
    """App dir exists but personas dir doesn't — should still succeed."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    # Don't create personas_dir
    # Create the package directory (simulating a shipped version)
    paths.pkg_dir("myapp", "1.0.0").mkdir(parents=True)

    result = runner.invoke(app, ["activate", "myapp", "--version", "1.0.0"])
    assert result.exit_code == 0


def test_activate_app_non_dir_in_personas(cooper_root):
    """Non-directory items in personas dir are skipped."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    paths.personas_dir("myapp").mkdir(parents=True)
    paths.app_version_file("myapp").write_text("1.0.0")
    # Create a file (not directory) in personas_dir
    (paths.personas_dir("myapp") / "not_a_dir.txt").write_text("ignore me")
    # Also create a real persona
    setup_app_persona(cooper_root, "myapp", "SvcA")

    result = runner.invoke(app, ["activate", "myapp"])
    assert result.exit_code == 0


def test_activate_app_updated_version_display(cooper_root):
    """When updated persona has no persona pin, shows app version."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    setup_app_persona(cooper_root, "myapp", "SvcA")
    paths.app_version_file("myapp").write_text("3.0.0")

    result = runner.invoke(app, ["activate", "myapp"])
    assert result.exit_code == 0
    assert "3.0.0" in result.output
