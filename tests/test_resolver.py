import pytest
from pathlib import Path

from cooper.resolver import CooperError, resolve


def _make_persona(root: Path, app: str, persona: str) -> Path:
    """Helper: create app/personas/persona directory."""
    d = root / "apps" / app / "personas" / persona
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# resolve with explicit app/persona
# ---------------------------------------------------------------------------

def test_resolve_explicit_found(tmp_path):
    _make_persona(tmp_path, "riskagg", "SvcA")
    app, persona = resolve("riskagg/SvcA", tmp_path)
    assert app == "riskagg"
    assert persona == "SvcA"


def test_resolve_explicit_not_found(tmp_path):
    (tmp_path / "apps" / "riskagg").mkdir(parents=True, exist_ok=True)
    with pytest.raises(CooperError, match="not found"):
        resolve("riskagg/SvcA", tmp_path)


# ---------------------------------------------------------------------------
# resolve bare persona name
# ---------------------------------------------------------------------------

def test_resolve_bare_single_match(tmp_path, capsys):
    _make_persona(tmp_path, "riskagg", "SvcA")
    app, persona = resolve("SvcA", tmp_path)
    assert app == "riskagg"
    assert persona == "SvcA"


def test_resolve_bare_no_match(tmp_path):
    (tmp_path / "apps").mkdir(parents=True)
    with pytest.raises(CooperError, match="not found"):
        resolve("SvcA", tmp_path)


def test_resolve_bare_ambiguous(tmp_path):
    _make_persona(tmp_path, "app1", "SvcA")
    _make_persona(tmp_path, "app2", "SvcA")
    with pytest.raises(CooperError, match="ambiguous"):
        resolve("SvcA", tmp_path)


def test_resolve_bare_no_apps_dir(tmp_path):
    # apps dir doesn't exist at all — glob returns empty
    with pytest.raises(CooperError, match="not found"):
        resolve("SvcA", tmp_path)
