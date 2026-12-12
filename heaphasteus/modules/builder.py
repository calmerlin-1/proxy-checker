"""Payload assembly: validate -> render -> encode/wrap -> BuildResult."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import encoder, obfuscator, renderer
from .errors import BuildError
from .loader import Registry, load_registry
from .specs import PayloadSpec

_EXT_BY_LANGUAGE = {
    "bash": "sh",
    "sh": "sh",
    "python": "py",
    "php": "php",
    "powershell": "ps1",
    "c": "c",
    "text": "txt",
}


@dataclass(frozen=True)
class BuildResult:
    """A fully assembled payload, ready to save."""

    spec: PayloadSpec
    values: dict[str, str]
    encoding: str
    wrapper: str
    text: str
    filename: str
    created: str
    sha256: str
    hint: str = ""
    notes: str = ""

    @property
    def size(self) -> int:
        return len(self.text.encode("utf-8"))

    @property
    def language(self) -> str:
        return self.spec.language

    @property
    def slug(self) -> str:
        return self.spec.slug

    def manifest_record(self, path: Path, root: Path) -> dict:
        options = {}
        for option in self.spec.options:
            value = self.values.get(option.name, "")
            options[option.name] = "********" if option.secret else value
        try:
            relative = str(path.relative_to(root))
        except ValueError:
            relative = str(path)
        return {
            "created": self.created,
            "slug": self.spec.slug,
            "name": self.spec.name,
            "file": relative,
            "size": self.size,
            "sha256": self.sha256,
            "encoding": self.encoding,
            "wrapper": self.wrapper,
            "options": options,
        }


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _hint(spec: PayloadSpec, values: dict[str, str], filename: str) -> str:
    stem = Path(filename).stem
    if spec.language == "c":
        return f"gcc {filename} -o {stem} && ./{stem}"
    if spec.slug == "persistence/systemd":
        unit = values.get("UNIT_NAME", "payload")
        return (
            f"sudo cp {filename} /etc/systemd/system/{unit}.service && "
            f"sudo systemctl daemon-reload && sudo systemctl enable --now {unit}"
        )
    if spec.slug == "persistence/cron":
        return "Installs the crontab entry for the current user."
    if spec.slug == "persistence/registry":
        return "Run from a Windows command prompt as the target user."
    if spec.language == "powershell":
        return "Run with: powershell -NoP -NonI -W Hidden -File " + filename
    if spec.language in {"bash", "sh"}:
        return f"chmod +x {filename} && ./{filename}"
    if spec.language == "python":
        return f"python3 {filename}"
    if spec.language == "php":
        return f"php {filename}"
    return ""


def build(
    spec: PayloadSpec,
    values: dict[str, str],
    encoding: str = "none",
    wrapper: str = "none",
    *,
    registry: Registry | None = None,
    timestamp: str | None = None,
) -> BuildResult:
    """Assemble *spec* with *values*.

    ``encoding`` and ``wrapper`` are mutually exclusive: an encoding changes the
    representation, a wrapper produces an executable launcher around the raw
    payload.
    """
    if encoding not in encoder.ENCODERS:
        raise BuildError(f"unknown encoder {encoding!r}")
    if wrapper not in obfuscator.WRAPPERS:
        raise BuildError(f"unknown wrapper {wrapper!r}")
    if encoding != "none" and wrapper != "none":
        raise BuildError("choose either an encoding or a wrapper, not both")

    registry = registry or load_registry()
    clean_values = renderer.validate_values(spec, values)

    template = registry.read_template(spec)
    text = renderer.render(template, clean_values)

    if encoding != "none":
        text = encoder.encode(text, encoding)
    if wrapper != "none":
        text = obfuscator.wrap(text, wrapper, spec.language)

    created = timestamp or _timestamp()
    extension = (
        _EXT_BY_LANGUAGE.get(spec.language, spec.extension)
        if wrapper != "none"
        else spec.extension
    )
    filename = f"{created}_{spec.slug.replace('/', '_')}.{extension}"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()

    return BuildResult(
        spec=spec,
        values=clean_values,
        encoding=encoding,
        wrapper=wrapper,
        text=text,
        filename=filename,
        created=created,
        sha256=digest,
        hint=_hint(spec, clean_values, filename),
        notes=spec.notes,
    )
