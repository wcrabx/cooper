from pathlib import Path

import pytest
from typer.testing import CliRunner

from cooper.config import CooperPaths
from cooper.main import app
from cooper.plumbing import init_bare

runner = CliRunner()


def make_props(root: Path, app_name: str, persona: str, content: str):
    paths = CooperPaths(root)
    paths.persona_dir(app_name, persona).mkdir(parents=True)
    repo = paths.config_git(app_name)
    if not repo.exists():
        init_bare(repo)
    props = paths.app_properties(app_name, persona)
    props.write_text(content)


# ---------------------------------------------------------------------------

def test_diff_identical(cooper_root):
    content = "# Cooper baked config\n# app=myapp version=1.0 config=abc\n# baked=now\n\nkey=value\n"
    make_props(cooper_root, "myapp", "SvcA", content)
    make_props(cooper_root, "myapp", "SvcB", content)

    result = runner.invoke(app, ["diff", "myapp/SvcA", "myapp/SvcB"])
    assert result.exit_code == 0
    assert "identical" in result.output


def test_diff_different_values(cooper_root):
    make_props(cooper_root, "myapp", "SvcA", "key=value1\n")
    make_props(cooper_root, "myapp", "SvcB", "key=value2\n")

    result = runner.invoke(app, ["diff", "myapp/SvcA", "myapp/SvcB"])
    assert result.exit_code == 0
    assert "Different" in result.output or "value1" in result.output


def test_diff_only_in_one(cooper_root):
    make_props(cooper_root, "myapp", "SvcA", "onlyme=yes\nshared=1\n")
    make_props(cooper_root, "myapp", "SvcB", "shared=1\n")

    result = runner.invoke(app, ["diff", "myapp/SvcA", "myapp/SvcB"])
    assert result.exit_code == 0
    assert "onlyme" in result.output


def test_diff_only_in_second(cooper_root):
    make_props(cooper_root, "myapp", "SvcA", "shared=1\n")
    make_props(cooper_root, "myapp", "SvcB", "onlyyou=yes\nshared=1\n")

    result = runner.invoke(app, ["diff", "myapp/SvcA", "myapp/SvcB"])
    assert result.exit_code == 0
    assert "onlyyou" in result.output


def test_diff_first_props_missing(cooper_root):
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcA").mkdir(parents=True)
    repo = paths.config_git("myapp")
    init_bare(repo)
    make_props(cooper_root, "myapp", "SvcB", "key=val\n")

    result = runner.invoke(app, ["diff", "myapp/SvcA", "myapp/SvcB"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_diff_second_props_missing(cooper_root):
    make_props(cooper_root, "myapp", "SvcA", "key=val\n")
    paths = CooperPaths(cooper_root)
    paths.persona_dir("myapp", "SvcB").mkdir(parents=True)

    result = runner.invoke(app, ["diff", "myapp/SvcA", "myapp/SvcB"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_diff_persona_not_found(cooper_root):
    result = runner.invoke(app, ["diff", "myapp/Ghost1", "myapp/Ghost2"])
    assert result.exit_code == 1
