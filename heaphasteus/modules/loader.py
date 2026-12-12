"""Discovery and validation of payload specs and templates."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .errors import SpecError
from .renderer import extract_placeholders
from .specs import PayloadSpec

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODULES_DIR = PROJECT_ROOT / "modules"
TEMPLATES_DIR = MODULES_DIR / "templates"
SPEC_FILE = MODULES_DIR / "specs.json"


@dataclass(frozen=True)
class Registry:
    """An immutable collection of validated payload specs."""

    specs: tuple[PayloadSpec, ...]
    templates_dir: Path

    # -- lookup -------------------------------------------------------------

    def all(self) -> list[PayloadSpec]:
        return sorted(self.specs, key=lambda s: (s.category, s.name.lower()))

    def get(self, slug: str) -> PayloadSpec:
        for spec in self.specs:
            if spec.slug == slug:
                return spec
        raise KeyError(slug)

    def categories(self) -> list[str]:
        return sorted({spec.category for spec in self.specs})

    def by_category(self) -> dict[str, list[PayloadSpec]]:
        grouped: dict[str, list[PayloadSpec]] = {}
        for spec in self.all():
            grouped.setdefault(spec.category, []).append(spec)
        return grouped

    def search(self, query: str) -> list[PayloadSpec]:
        needle = query.strip().lower()
        if not needle:
            return self.all()
        results = []
        for spec in self.all():
            haystack = " ".join(
                (
                    spec.slug,
                    spec.name,
                    spec.category,
                    spec.description,
                    spec.language,
                    " ".join(spec.platforms),
                )
            ).lower()
            if needle in haystack:
                results.append(spec)
        return results

    def template_path(self, spec: PayloadSpec) -> Path:
        path = (self.templates_dir / spec.template).resolve()
        root = self.templates_dir.resolve()
        if root not in path.parents and path != root:
            raise SpecError(f"{spec.slug}: template escapes templates directory")
        return path

    def read_template(self, spec: PayloadSpec) -> str:
        if spec.inline_template:
            return spec.inline_template
        path = self.template_path(spec)
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SpecError(f"{spec.slug}: cannot read {path.name}: {exc}") from exc


def _validate_spec(spec: PayloadSpec, templates_dir: Path) -> None:
    if spec.inline_template:
        body = spec.inline_template
    else:
        template = (templates_dir / spec.template).resolve()
        root = templates_dir.resolve()
        if root not in template.parents and template != root:
            raise SpecError(f"{spec.slug}: template escapes templates directory")
        if not template.is_file():
            raise SpecError(f"{spec.slug}: missing template {spec.template}")

        try:
            body = template.read_text(encoding="utf-8")
        except OSError as exc:
            raise SpecError(f"{spec.slug}: cannot read {spec.template}: {exc}") from exc

    placeholders = extract_placeholders(body)
    declared = set(spec.option_names)
    undeclared = placeholders - declared
    if undeclared:
        raise SpecError(
            f"{spec.slug}: template uses undeclared option(s): "
            f"{', '.join(sorted(undeclared))}"
        )

    unused = declared - placeholders
    if unused:
        raise SpecError(
            f"{spec.slug}: option(s) never used by template: "
            f"{', '.join(sorted(unused))}"
        )


def load_registry(
    spec_file: Path | None = None,
    templates_dir: Path | None = None,
    extra_payloads: list[dict] | None = None,
) -> Registry:
    """Load, validate, and return the payload registry.

    ``extra_payloads`` lets plugins add specs without editing ``specs.json``.
    """
    spec_file = spec_file or SPEC_FILE
    templates_dir = templates_dir or TEMPLATES_DIR

    try:
        raw = json.loads(spec_file.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SpecError(f"cannot read {spec_file}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SpecError(f"{spec_file.name} is not valid JSON: {exc}") from exc

    if not isinstance(raw, dict) or not isinstance(raw.get("payloads"), list):
        raise SpecError(f"{spec_file.name} must contain a 'payloads' list")

    entries = list(raw["payloads"])
    if extra_payloads:
        entries.extend(extra_payloads)

    specs: list[PayloadSpec] = []
    seen: set[str] = set()
    for entry in entries:
        spec = PayloadSpec.from_dict(entry)
        if spec.slug in seen:
            raise SpecError(f"duplicate payload slug: {spec.slug}")
        seen.add(spec.slug)
        _validate_spec(spec, templates_dir)
        specs.append(spec)

    if not specs:
        raise SpecError("no payloads defined")

    return Registry(tuple(specs), templates_dir)
