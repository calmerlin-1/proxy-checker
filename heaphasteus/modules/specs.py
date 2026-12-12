"""Payload and option models.

A :class:`PayloadSpec` describes one renderable payload.  The actual body lives
in ``modules/templates/<category>/<name>.txt`` and uses ``{{OPTION}}``
placeholders.  Specs are loaded from ``modules/specs.json`` by
:mod:`modules.loader`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable
from urllib.parse import urlparse

from .errors import OptionError, SpecError

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

OPTION_KINDS = {
    "text": "Free-form text",
    "host": "Hostname or IP address",
    "port": "TCP/UDP port (1-65535)",
    "int": "Integer",
    "bool": "Boolean (true/false)",
    "choice": "One of a fixed set",
    "url": "HTTP(S) URL",
    "path": "Filesystem path",
}

DANGER_LEVELS = ("low", "medium", "high")

TRANSPORTS = {"tcp", "tls", "https", "ssh", "local", "none", "http"}

LANGUAGES = {"bash", "sh", "python", "php", "powershell", "c", "text"}

_EXTENSIONS = {
    "bash": "sh",
    "sh": "sh",
    "python": "py",
    "php": "php",
    "powershell": "ps1",
    "c": "c",
    "text": "txt",
}

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*$")
_HOST_RE = re.compile(r"^[A-Za-z0-9._:\-\[\]]+$")
_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_LANG_RE = re.compile(r"^[a-z][a-z0-9_-]*$")

_TRUE = {"1", "true", "yes", "on", "y"}
_FALSE = {"0", "false", "no", "off", "n"}


# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Option:
    """One configurable value in a payload."""

    name: str
    description: str = ""
    default: str = ""
    required: bool = True
    kind: str = "text"
    choices: tuple[str, ...] = ()
    secret: bool = False

    def __post_init__(self) -> None:
        if not _NAME_RE.match(self.name):
            raise SpecError(f"invalid option name: {self.name!r}")
        if self.kind not in OPTION_KINDS:
            raise SpecError(
                f"option {self.name}: unknown kind {self.kind!r} "
                f"(expected one of {', '.join(sorted(OPTION_KINDS))})"
            )
        if self.kind == "choice" and not self.choices:
            raise SpecError(f"option {self.name}: choice kind needs choices")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Option":
        if not isinstance(data, dict):
            raise SpecError("option entries must be objects")
        try:
            name = data["name"]
        except KeyError as exc:
            raise SpecError("option is missing 'name'") from exc

        choices = data.get("choices", ())
        if isinstance(choices, str):
            choices = (choices,)
        if not isinstance(choices, (list, tuple)):
            raise SpecError(f"option {name}: choices must be a list")

        return cls(
            name=str(name),
            description=str(data.get("description", "")),
            default=str(data.get("default", "")),
            required=bool(data.get("required", True)),
            kind=str(data.get("kind", "text")),
            choices=tuple(str(c) for c in choices),
            secret=bool(data.get("secret", False)),
        )

    # -- validation ---------------------------------------------------------

    def normalize(self, value: Any) -> str:
        """Validate *value* and return its canonical string form."""
        raw = "" if value is None else str(value)
        text = raw.strip()

        if self.required and not text:
            raise OptionError(f"{self.name} is required")

        if not text:
            return ""

        if self.kind == "port":
            try:
                port = int(text, 10)
            except ValueError as exc:
                raise OptionError(f"{self.name} must be a port number") from exc
            if not 1 <= port <= 65535:
                raise OptionError(f"{self.name} must be between 1 and 65535")
            return str(port)

        if self.kind == "int":
            try:
                return str(int(text, 10))
            except ValueError as exc:
                raise OptionError(f"{self.name} must be an integer") from exc

        if self.kind == "bool":
            low = text.lower()
            if low in _TRUE:
                return "true"
            if low in _FALSE:
                return "false"
            raise OptionError(f"{self.name} must be true or false")

        if self.kind == "choice":
            if text not in self.choices:
                allowed = ", ".join(self.choices)
                raise OptionError(f"{self.name} must be one of: {allowed}")
            return text

        if self.kind == "host":
            if not _HOST_RE.match(text):
                raise OptionError(f"{self.name} is not a valid host or IP")
            return text

        if self.kind == "url":
            parsed = urlparse(text)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise OptionError(f"{self.name} must be an http(s) URL")
            return text

        if self.kind == "path":
            if any(ch in text for ch in "\x00\r\n"):
                raise OptionError(f"{self.name} contains an illegal character")
            return text

        # text
        if "\x00" in text:
            raise OptionError(f"{self.name} contains a NUL byte")
        return raw


# ---------------------------------------------------------------------------
# Payload specs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PayloadSpec:
    """Metadata for a single payload template."""

    slug: str
    name: str
    category: str
    description: str
    template: str
    language: str
    inline_template: str = ""
    extension: str = ""
    platforms: tuple[str, ...] = field(default_factory=tuple)
    danger: str = "medium"
    notes: str = ""
    requires: tuple[str, ...] = field(default_factory=tuple)
    transport: str = "tcp"
    reliability: int = 3
    stealth: int = 3
    interactive: bool = False
    options: tuple[Option, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not _SLUG_RE.match(self.slug):
            raise SpecError(f"invalid slug: {self.slug!r} (expected category/name)")
        if self.category != self.slug.split("/", 1)[0]:
            raise SpecError(f"{self.slug}: category must match slug prefix")
        if not _LANG_RE.match(self.language):
            raise SpecError(f"{self.slug}: invalid language {self.language!r}")
        if self.danger not in DANGER_LEVELS:
            raise SpecError(f"{self.slug}: danger must be one of {DANGER_LEVELS}")
        if self.transport not in TRANSPORTS:
            raise SpecError(
                f"{self.slug}: transport must be one of {sorted(TRANSPORTS)}"
            )
        if not 1 <= self.reliability <= 5:
            raise SpecError(f"{self.slug}: reliability must be 1-5")
        if not 1 <= self.stealth <= 5:
            raise SpecError(f"{self.slug}: stealth must be 1-5")
        if not self.name.strip():
            raise SpecError(f"{self.slug}: name is required")
        if not self.template.strip() and not self.inline_template.strip():
            raise SpecError(f"{self.slug}: template or inline_template is required")

        names = [opt.name for opt in self.options]
        if len(names) != len(set(names)):
            raise SpecError(f"{self.slug}: duplicate option names")
        if self.extension.startswith("."):
            object.__setattr__(self, "extension", self.extension[1:])
        if not self.extension:
            object.__setattr__(
                self, "extension", _EXTENSIONS.get(self.language, "txt")
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PayloadSpec":
        if not isinstance(data, dict):
            raise SpecError("payload entries must be objects")
        required = ("slug", "name", "category", "description", "language")
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise SpecError(f"payload is missing: {', '.join(missing)}")

        options = data.get("options", [])
        if not isinstance(options, list):
            raise SpecError(f"{data['slug']}: options must be a list")

        platforms = data.get("platforms", ())
        if isinstance(platforms, str):
            platforms = (platforms,)
        if not isinstance(platforms, (list, tuple)):
            raise SpecError(f"{data['slug']}: platforms must be a list")

        requires = data.get("requires", ())
        if isinstance(requires, str):
            requires = (requires,)
        if not isinstance(requires, (list, tuple)):
            raise SpecError(f"{data['slug']}: requires must be a list")

        return cls(
            slug=str(data["slug"]),
            name=str(data["name"]),
            category=str(data["category"]),
            description=str(data["description"]),
            template=str(data.get("template", "")),
            language=str(data["language"]),
            inline_template=str(data.get("inline_template", "")),
            extension=str(data.get("extension", "")),
            platforms=tuple(str(p) for p in platforms),
            danger=str(data.get("danger", "medium")),
            notes=str(data.get("notes", "")),
            requires=tuple(str(r) for r in requires),
            transport=str(data.get("transport", "tcp")),
            reliability=int(data.get("reliability", 3)),
            stealth=int(data.get("stealth", 3)),
            interactive=bool(data.get("interactive", False)),
            options=tuple(Option.from_dict(opt) for opt in options),
        )

    # -- helpers ------------------------------------------------------------

    def option(self, name: str) -> Option:
        for opt in self.options:
            if opt.name == name:
                return opt
        raise OptionError(f"{self.slug} has no option {name!r}")

    def defaults(self) -> dict[str, str]:
        return {opt.name: opt.default for opt in self.options}

    @property
    def option_names(self) -> Iterable[str]:
        return (opt.name for opt in self.options)

    @property
    def platform_label(self) -> str:
        return ", ".join(self.platforms) if self.platforms else "any"
