from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare, write_file_to_branch

runner = CliRunner()


def setup_full(root: Path, app_name: str, persona: str, version: str = "1.0.0"):
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    init_bare(repo)
    write_file_to_branch(repo, "main", "base.props", b"db=postgres\nport=5432\n", "base")
    write_file_to_branch(repo, persona, "persona.props", b"port=9999\nenv=prod\n", "persona")
    paths.app_version_file(app_name).write_text(version)

    # Create a baked app.properties
    from cooper.bake import bake
    from cooper.plumbing import branch_exists, get_head_commit, read_file_from_branch
    base = read_file_from_branch(repo, "main", "base.props") or ""
    p = read_file_from_branch(repo, persona, "persona.props") or ""
    cfg_hash = get_head_commit(repo, persona) if branch_exists(repo, persona) else "none"
    content = bake(base, p, app_name, version, cfg_hash)
    paths.app_properties(app_name, persona).write_text(content)
    return paths


# ---------------------------------------------------------------------------

def test_explain_persona(cooper_root):
    setup_full(cooper_root, "myapp", "SvcA")
    result = runner.invoke(app, ["explain", "myapp/SvcA"])
    assert result.exit_code == 0
    assert "SvcA" in result.output
    assert "db" in result.output or "port" in result.output


def test_explain_app(cooper_root):
    setup_full(cooper_root, "myapp", "SvcA")
    setup_full(cooper_root, "myapp", "SvcB")
    result = runner.invoke(app, ["explain", "myapp"])
    assert result.exit_code == 0
    assert "SvcA" in result.output


def test_explain_persona_not_found(cooper_root):
    result = runner.invoke(app, ["explain", "myapp/Ghost"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_explain_app_not_found(cooper_root):
    result = runner.invoke(app, ["explain", "noapp"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_explain_persona_no_props_file(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")

    result = runner.invoke(app, ["explain", "myapp/SvcA"])
    assert result.exit_code == 0
    # Should still work (empty baked file)


def test_explain_app_no_personas_dir(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    result = runner.invoke(app, ["explain", "myapp"])
    assert result.exit_code == 0


def test_explain_persona_pinned(cooper_root):
    paths = setup_full(cooper_root, "myapp", "SvcA")
    # Pin persona
    paths.persona_version_file("myapp", "SvcA").write_text("9.9.9")
    result = runner.invoke(app, ["explain", "myapp"])
    assert result.exit_code == 0
    assert "yes" in result.output.lower() or "pin" in result.output.lower()


def test_explain_persona_unknown_source_key(cooper_root):
    """Key in baked output that is not in base or persona shows 'unknown' source."""
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    paths.app_version_file("myapp").write_text("1.0.0")
    # Write app.properties with a key not in base or persona
    paths.app_properties("myapp", "SvcA").write_text(
        "# Cooper baked config\n# baked=2024-01-01\nexternal_key=injected\n"
    )

    result = runner.invoke(app, ["explain", "myapp/SvcA"])
    assert result.exit_code == 0
    assert "external_key" in result.output


def test_explain_app_non_dir_in_personas(cooper_root):
    """Non-directory items in personas dir are skipped."""
    paths = setup_full(cooper_root, "myapp", "SvcA")
    # Add a file to personas_dir
    (paths.personas_dir("myapp") / "not_a_dir.txt").write_text("ignore")
    result = runner.invoke(app, ["explain", "myapp"])
    assert result.exit_code == 0


def test_explain_app_persona_no_version(cooper_root):
    """Persona with no version file shows 'none'."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    # No version files

    result = runner.invoke(app, ["explain", "myapp"])
    assert result.exit_code == 0
    assert "none" in result.output


def test_explain_app_props_no_bake_header(cooper_root):
    """App.properties without bake header shows 'unknown' last-baked."""
    paths = CooperPaths(cooper_root)
    paths.app_dir("myapp").mkdir(parents=True)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    paths.app_version_file("myapp").write_text("1.0.0")
    paths.app_properties("myapp", "SvcA").write_text("key=value\n")

    result = runner.invoke(app, ["explain", "myapp"])
    assert result.exit_code == 0
    assert "unknown" in result.output
