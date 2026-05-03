from cooper.bake import bake, get_override_keys, parse_properties


# ---------------------------------------------------------------------------
# parse_properties
# ---------------------------------------------------------------------------

def test_parse_properties_basic():
    content = "key=value\nfoo=bar\n"
    result = parse_properties(content)
    assert result == {"key": "value", "foo": "bar"}


def test_parse_properties_skip_blank():
    content = "\nkey=value\n\n"
    result = parse_properties(content)
    assert result == {"key": "value"}


def test_parse_properties_skip_comments():
    content = "# this is a comment\nkey=value\n"
    result = parse_properties(content)
    assert result == {"key": "value"}


def test_parse_properties_strip_whitespace():
    content = "  key  =  value  \n"
    result = parse_properties(content)
    assert result == {"key": "value"}


def test_parse_properties_value_with_equals():
    content = "url=http://host:8080/path?a=b\n"
    result = parse_properties(content)
    assert result == {"url": "http://host:8080/path?a=b"}


def test_parse_properties_empty():
    result = parse_properties("")
    assert result == {}


def test_parse_properties_line_without_equals():
    # A line with no "=" is skipped (covers the 11->7 branch)
    content = "no_equals_here\nkey=value\n"
    result = parse_properties(content)
    assert result == {"key": "value"}


# ---------------------------------------------------------------------------
# bake
# ---------------------------------------------------------------------------

def test_bake_basic():
    base = "db=postgres\nport=5432\n"
    persona = "port=9999\n"
    result = bake(base, persona, "myapp", "1.0.0", "abcdef1234567890")
    assert "# Cooper baked config" in result
    assert "# app=myapp version=1.0.0 config=abcdef12" in result
    assert "# baked=" in result
    assert "db=postgres" in result
    assert "port=9999" in result
    # Keys sorted
    lines = [l for l in result.splitlines() if l and not l.startswith("#")]
    assert lines == sorted(lines)


def test_bake_persona_wins():
    base = "x=base\ny=base\n"
    persona = "x=persona\n"
    result = bake(base, persona, "app", "1.0", "hash")
    props = parse_properties(result)
    assert props["x"] == "persona"
    assert props["y"] == "base"


def test_bake_short_hash_none():
    result = bake("", "", "app", "1.0", "")
    assert "config=none" in result


def test_bake_short_hash_short_string():
    result = bake("", "", "app", "1.0", "abc")
    assert "config=abc" in result


def test_bake_returns_sorted_keys():
    base = "z=1\na=2\nm=3\n"
    result = bake(base, "", "app", "1.0", "hash")
    lines = [l for l in result.splitlines() if l and not l.startswith("#")]
    assert lines == sorted(lines)


# ---------------------------------------------------------------------------
# get_override_keys
# ---------------------------------------------------------------------------

def test_get_override_keys_persona_overrides():
    base = "x=1\ny=2\n"
    persona = "x=99\n"
    overrides = get_override_keys(base, persona)
    assert "x" in overrides
    assert overrides["x"] == ("1", "99")
    assert "y" not in overrides


def test_get_override_keys_persona_adds_new():
    base = "x=1\n"
    persona = "newkey=hello\n"
    overrides = get_override_keys(base, persona)
    assert "newkey" in overrides
    assert overrides["newkey"] == (None, "hello")


def test_get_override_keys_same_value_not_returned():
    base = "x=same\n"
    persona = "x=same\n"
    overrides = get_override_keys(base, persona)
    assert "x" not in overrides


def test_get_override_keys_empty():
    overrides = get_override_keys("", "")
    assert overrides == {}
