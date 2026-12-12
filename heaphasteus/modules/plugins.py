"""Plugin discovery and loading.

Plugins are Python files in ``plugins/`` (project-local) or
``~/.config/heaphasteus/plugins`` (user-local).  Each plugin exposes:

    def register(api):
        api.add_payload({...})
        api.add_language_pack(pack)
        api.add_command("name", handler, "help text")

Payload specs can use ``inline_template`` so a plugin does not need to write
into the core templates directory.  Commands receive the active session and a
list of arguments; they may be sync or async and should use ``session.say()``.
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import capabilities
from .capabilities import LanguagePack
from .loader import PROJECT_ROOT, load_registry

PLUGIN_DIRS = (
    PROJECT_ROOT / "plugins",
    Path.home() / ".config" / "heaphasteus" / "plugins",
)


@dataclass
class PluginAPI:
    """The surface a plugin is allowed to touch during registration."""

    name: str
    path: Path
    payload_specs: list[dict[str, Any]] = field(default_factory=list)
    language_packs: list[LanguagePack] = field(default_factory=list)
    commands: dict[str, tuple[Callable, str]] = field(default_factory=dict)

    def add_payload(self, spec: dict[str, Any]) -> None:
        if not isinstance(spec, dict):
            raise TypeError("add_payload expects a dict")
        self.payload_specs.append(spec)

    def add_language_pack(self, pack: LanguagePack) -> None:
        if not isinstance(pack, LanguagePack):
            raise TypeError("add_language_pack expects a LanguagePack")
        self.language_packs.append(pack)

    def add_command(
        self, name: str, handler: Callable, help_text: str = ""
    ) -> None:
        key = name.strip().lower()
        if not key:
            raise ValueError("command name cannot be empty")
        if key in self.commands:
            raise ValueError(f"duplicate plugin command: {key}")
        self.commands[key] = (handler, help_text)


@dataclass
class LoadedPlugins:
    """Everything discovered during a plugin load."""

    plugins: list[PluginAPI] = field(default_factory=list)
    payload_specs: list[dict[str, Any]] = field(default_factory=list)
    language_packs: list[LanguagePack] = field(default_factory=list)
    commands: dict[str, tuple[Callable, str]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.plugins)

    def summary(self) -> str:
        bits = [f"{self.count} plugin(s)"]
        if self.payload_specs:
            bits.append(f"{len(self.payload_specs)} payload(s)")
        if self.language_packs:
            bits.append(f"{len(self.language_packs)} language pack(s)")
        if self.commands:
            bits.append(f"{len(self.commands)} command(s)")
        if self.errors:
            bits.append(f"{len(self.errors)} error(s)")
        return ", ".join(bits)


def _load_file(path: Path) -> PluginAPI:
    module_name = f"heaphasteus_plugin_{path.stem}_{abs(hash(path))}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot create import spec for {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)

    register = getattr(module, "register", None)
    if not callable(register):
        raise AttributeError("plugin has no register(api) function")

    api = PluginAPI(name=path.stem, path=path)
    result = register(api)
    if result is not None:
        raise TypeError("register(api) must not return a value")
    return api


def load_plugins(dirs: tuple[Path, ...] | None = None) -> LoadedPlugins:
    """Discover and import every plugin, returning its contributions."""
    loaded = LoadedPlugins()
    seen_paths: set[Path] = set()

    for directory in dirs or PLUGIN_DIRS:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.py")):
            if path.name.startswith("_"):
                continue
            resolved = path.resolve()
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            try:
                api = _load_file(path)
            except Exception as exc:
                loaded.errors.append(
                    f"{path.name}: {type(exc).__name__}: {exc}"
                )
                continue
            loaded.plugins.append(api)
            loaded.payload_specs.extend(api.payload_specs)
            loaded.language_packs.extend(api.language_packs)
            for name, (handler, help_text) in api.commands.items():
                if name in loaded.commands:
                    loaded.errors.append(
                        f"{path.name}: duplicate command {name!r} ignored"
                    )
                    continue
                loaded.commands[name] = (handler, help_text)

    for pack in loaded.language_packs:
        try:
            capabilities.register_pack(pack, replace=True)
        except Exception as exc:
            loaded.errors.append(
                f"language pack {pack.language}: {type(exc).__name__}: {exc}"
            )

    return loaded


def bootstrap(
    dirs: tuple[Path, ...] | None = None,
) -> tuple[Any, LoadedPlugins]:
    """Load plugins, register packs, and build the merged registry."""
    loaded = load_plugins(dirs)
    registry = load_registry(extra_payloads=loaded.payload_specs)
    return registry, loaded


def format_errors(loaded: LoadedPlugins, *, traceback_too: bool = False) -> str:
    if not loaded.errors:
        return ""
    lines = ["plugin errors:"]
    lines.extend(f"  - {error}" for error in loaded.errors)
    return "\n".join(lines)
