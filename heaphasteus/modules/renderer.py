"""Template rendering and option validation."""

from __future__ import annotations

import re
from typing import Any, Mapping

from .errors import RenderError
from .specs import PayloadSpec

PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def extract_placeholders(text: str) -> set[str]:
    """Return every ``{{NAME}}`` placeholder used in *text*."""
    return set(PLACEHOLDER_RE.findall(text))


def validate_values(
    spec: PayloadSpec, values: Mapping[str, Any]
) -> dict[str, str]:
    """Validate *values* against *spec* and fill in defaults.

    Unknown keys are rejected so typos don't silently do nothing.
    """
    known = set(spec.option_names)
    unknown = set(values) - known
    if unknown:
        raise RenderError(
            f"{spec.slug}: unknown option(s): {', '.join(sorted(unknown))}"
        )

    normalized: dict[str, str] = {}
    for option in spec.options:
        raw = values.get(option.name, option.default)
        normalized[option.name] = option.normalize(raw)
    return normalized


def render(template: str, values: Mapping[str, str]) -> str:
    """Replace ``{{NAME}}`` placeholders with values from *values*."""
    used = extract_placeholders(template)
    missing = used - set(values)
    if missing:
        raise RenderError(
            f"template is missing value(s): {', '.join(sorted(missing))}"
        )

    def replace(match: re.Match[str]) -> str:
        return values[match.group(1)]

    return PLACEHOLDER_RE.sub(replace, template)
