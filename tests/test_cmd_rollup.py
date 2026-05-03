import tarfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare

runner = CliRunner()


def setup_rollup(root: Path, app_name: str, persona: str, version: str = "1.0.0"):
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    init_bare(repo)
    paths.app_version_file(app_name).write_text(version)

    # Create pkg_dir with .venv
    pkg_dir = paths.pkg_dir(app_name, version)
    (pkg_dir / ".venv" / "bin").mkdir(parents=True)
    (pkg_dir / ".venv" / "bin" / app_name).write_text("#!/bin/bash\n")

    # Write app.properties
    paths.app_properties(app_name, persona).write_text(
        "# Cooper baked config\ndb=postgres\n"
    )
    return paths


# ---------------------------------------------------------------------------

def test_rollup_success(cooper_root, tmp_path):
    setup_rollup(cooper_root, "myapp", "SvcA")
    out = tmp_path / "out.tar.gz"
    result = runner.invoke(app, ["rollup", "myapp/SvcA", "--output", str(out)])
    assert result.exit_code == 0
    assert "rollup created" in result.output
    assert out.exists()
    # Check contents
    with tarfile.open(str(out), "r:gz") as tar:
        names = tar.getnames()
    assert "app.properties" in names
    assert "run.sh" in names


def test_rollup_default_output(cooper_root, monkeypatch, tmp_path):
    setup_rollup(cooper_root, "myapp", "SvcA", "2.0.0")
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["rollup", "myapp/SvcA"])
    assert result.exit_code == 0
    expected = tmp_path / "SvcA-2.0.0.tar.gz"
    assert expected.exists()


def test_rollup_no_pkg_dir(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    init_bare(paths.config_git("myapp"))
    paths.app_version_file("myapp").write_text("1.0.0")
    paths.app_properties("myapp", "SvcA").write_text("x=1\n")
    # Don't create pkg_dir

    result = runner.invoke(app, ["rollup", "myapp/SvcA"])
    assert result.exit_code == 1
    assert "pkg_dir not found" in result.output


def test_rollup_no_app_properties(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    init_bare(paths.config_git("myapp"))
    paths.app_version_file("myapp").write_text("1.0.0")
    paths.pkg_dir("myapp", "1.0.0").mkdir(parents=True)
    # Don't create app.properties

    result = runner.invoke(app, ["rollup", "myapp/SvcA"])
    assert result.exit_code == 1
    assert "app.properties not found" in result.output


def test_rollup_persona_not_found(cooper_root):
    result = runner.invoke(app, ["rollup", "myapp/Ghost"])
    assert result.exit_code == 1


def test_rollup_no_venv_dir(cooper_root, tmp_path):
    """Rollup works even when .venv dir doesn't exist in pkg_dir."""
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    init_bare(paths.config_git("myapp"))
    paths.app_version_file("myapp").write_text("1.0.0")
    # pkg_dir without .venv
    paths.pkg_dir("myapp", "1.0.0").mkdir(parents=True)
    paths.app_properties("myapp", "SvcA").write_text(
        "# Cooper baked config\ndb=postgres\n"
    )

    out = tmp_path / "out.tar.gz"
    result = runner.invoke(app, ["rollup", "myapp/SvcA", "--output", str(out)])
    assert result.exit_code == 0
    assert out.exists()
    with tarfile.open(str(out), "r:gz") as tar:
        names = tar.getnames()
    assert "app.properties" in names
    assert "run.sh" in names
    # venv/.venv should NOT be in the archive
    assert not any(n.startswith("venv") for n in names)
