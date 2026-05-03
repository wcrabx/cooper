from datetime import datetime, timezone


def parse_properties(content: str) -> dict[str, str]:
    """Parse a .properties file into a dict. Skips blanks and comments."""
    result: dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" in stripped:
            key, _, value = stripped.partition("=")
            result[key.strip()] = value.strip()
    return result


def bake(
    base: str,
    persona: str,
    app_name: str,
    version: str,
    config_hash: str,
) -> str:
    """
    Merge base + persona properties (persona wins), return baked file content.
    Keys are sorted alphabetically in the output.
    """
    base_keys = parse_properties(base)
    persona_keys = parse_properties(persona)

    merged = {**base_keys, **persona_keys}

    now = datetime.now(timezone.utc).isoformat()
    short_hash = config_hash[:8] if config_hash else "none"

    lines = [
        "# Cooper baked config",
        f"# app={app_name} version={version} config={short_hash}",
        f"# baked={now}",
        "",
    ]
    for key in sorted(merged.keys()):
        lines.append(f"{key}={merged[key]}")

    return "\n".join(lines) + "\n"


def get_override_keys(
    base: str, persona: str
) -> dict[str, tuple[str | None, str]]:
    """
    Return keys that persona overrides from base, or adds new.

    Returns {key: (base_value_or_None, persona_value)} for:
    - Keys in both base and persona but with different values
    - Keys only in persona (base_value = None)
    """
    base_keys = parse_properties(base)
    persona_keys = parse_properties(persona)

    result: dict[str, tuple[str | None, str]] = {}
    for key, p_val in persona_keys.items():
        b_val = base_keys.get(key)
        if b_val is None:
            # Only in persona
            result[key] = (None, p_val)
        elif b_val != p_val:
            # Different values
            result[key] = (b_val, p_val)
    return result
