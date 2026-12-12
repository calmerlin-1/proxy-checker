"""Metasploit-style command console for the TUI."""

from __future__ import annotations

import inspect
import shlex

from rich.table import Table

from . import encoder, obfuscator, output
from .errors import HeapError

HELP = """\
[bold]Commands[/bold]
  help [command]          show this help
  show payloads [cat]     list payloads (optionally by category)
  show options            current payload options
  show encoders           list encoders
  show wrappers           list wrappers for the current language
  show languages          list capability language packs
  plan                    rank techniques for the target profile
  profile                 show the current target profile
  auto                    load the best technique for the profile
  compose                 open the capability recipe composer
  search <text>           filter the module tree
  use <slug>              select a payload (e.g. use revshell/bash)
  set <OPT> <value>       set an option
  unset <OPT>             reset an option to its default
  options                 alias for show options
  info                    current payload details
  preview                 render without saving
  generate | run          render and save
  history                 recent builds
  clear                   clear the console
  exit | quit             leave heaphasteus
"""


def _table(*columns: str) -> Table:
    table = Table(show_header=True, header_style="bold cyan", box=None, pad_edge=False)
    for column in columns:
        table.add_column(column)
    return table


class ConsoleSession:
    """Interpret console lines against the running :class:`HeapApp`."""

    def __init__(self, app) -> None:
        self.app = app

    # -- helpers ------------------------------------------------------------

    def _current(self):
        spec = self.app.current
        if spec is None:
            raise HeapError(
                "no payload selected - try 'show payloads' then 'use <slug>'"
            )
        return spec

    def _say(self, content) -> None:
        self.app.log_console(content)

    def say(self, content) -> None:
        """Public alias used by plugin commands."""
        self._say(content)

    # -- dispatch -----------------------------------------------------------

    async def execute(self, line: str) -> None:
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            raise HeapError(f"parse error: {exc}") from exc
        if not parts:
            return

        command = parts[0].lower()
        args = parts[1:]

        if command in {"help", "?"}:
            self._say(HELP)
            plugin_commands = getattr(self.app, "plugin_commands", {})
            if plugin_commands:
                table = _table("Plugin command", "Help")
                for name, (_handler, help_text) in sorted(plugin_commands.items()):
                    table.add_row(name, help_text or "no help")
                self._say(table)
        elif command == "banner":
            self.app.banner()
        elif command in {"version", "ver"}:
            self._say("[bold green]heaphasteus[/bold green] v0.1.0")
        elif command == "plan":
            self.app.run_plan()
            self.app.show_tab("tab-plan")
            count = len(self.app.plan_entries)
            if count:
                self._say(
                    f"[green]{count}[/green] technique(s) ranked - "
                    "select a row and press Enter to load it"
                )
            else:
                self._say(
                    "[yellow]no techniques match[/yellow] - widen the profile "
                    "or enable lab mode"
                )
        elif command == "profile":
            self._show_profile()
        elif command == "auto":
            await self.app.load_best_plan()
        elif command == "compose":
            self.app.show_tab("tab-compose")
            self._say(
                "[green]compose[/green] - choose primitives, then press Render"
            )
        elif command == "show":
            await self._show(args)
        elif command in {"payloads", "modules"}:
            self._show_payloads(args[0] if args else None)
        elif command == "search":
            if not args:
                raise HeapError("usage: search <text>")
            query = " ".join(args)
            self.app.set_search(query)
            count = len(self.app.registry.search(query))
            self._say(f"[green]{count}[/green] payload(s) match {query!r}")
        elif command in {"use", "select"}:
            await self._use(args)
        elif command == "set":
            self._set(args)
        elif command in {"unset", "reset"}:
            self._unset(args)
        elif command in {"options", "opts"}:
            self._show_options()
        elif command == "info":
            self._info()
        elif command == "preview":
            self._preview()
        elif command in {"generate", "run", "build"}:
            await self.app.generate()
        elif command == "history":
            self._history()
        elif command in {"clear", "cls"}:
            self.app.clear_console()
        elif command in {"exit", "quit"}:
            self.app.exit()
        elif command in getattr(self.app, "plugin_commands", {}):
            await self._run_plugin(command, args)
        else:
            raise HeapError(f"unknown command {command!r} - type 'help'")

    # -- commands -----------------------------------------------------------

    async def _show(self, args: list[str]) -> None:
        what = args[0].lower() if args else "payloads"
        if what in {"payloads", "modules"}:
            self._show_payloads(args[1] if len(args) > 1 else None)
        elif what in {"options", "opts"}:
            self._show_options()
        elif what == "encoders":
            table = _table("Encoder", "Description")
            for name, description in encoder.ENCODERS.items():
                table.add_row(name, description)
            self._say(table)
        elif what == "wrappers":
            spec = self._current()
            table = _table("Wrapper", "Description")
            for name in obfuscator.supported_wrappers(spec.language):
                table.add_row(name, obfuscator.WRAPPERS[name])
            self._say(table)
        elif what == "languages":
            from . import capabilities

            table = _table("Language", "Name", "Version", "Primitives")
            for pack in capabilities.list_packs():
                table.add_row(
                    pack.language,
                    pack.name,
                    pack.version,
                    str(len(pack.primitives)),
                )
            self._say(table)
        elif what in {"commands", "plugins"}:
            plugin_commands = getattr(self.app, "plugin_commands", {})
            if not plugin_commands:
                self._say("[dim]no plugin commands[/dim]")
                return
            table = _table("Command", "Help")
            for name, (_handler, help_text) in sorted(plugin_commands.items()):
                table.add_row(name, help_text or "no help")
            self._say(table)
        else:
            raise HeapError(
                "usage: show payloads|options|encoders|wrappers|languages "
                "[category]"
            )

    def _show_payloads(self, category: str | None = None) -> None:
        specs = self.app.registry.all()
        if category:
            specs = [s for s in specs if s.category == category.lower()]
        if not specs:
            raise HeapError(f"no payloads in category {category!r}")
        table = _table("Slug", "Name", "Lang", "Platforms", "Danger")
        for spec in specs:
            table.add_row(
                spec.slug,
                spec.name,
                spec.language,
                spec.platform_label,
                spec.danger,
            )
        self._say(table)

    def _show_profile(self) -> None:
        profile = self.app.plan_profile()
        self._say(f"[bold]target:[/bold] {profile.describe()}")
        self._say(
            "[dim]change it in the Plan tab; 'plan' ranks, 'auto' loads the best[/dim]"
        )

    def _show_options(self) -> None:
        spec = self._current()
        try:
            values = self.app.collect_values()
        except HeapError:
            values = spec.defaults()
        table = _table("Option", "Value", "Kind", "Req", "Description")
        for option in spec.options:
            value = values.get(option.name, option.default)
            if option.secret and value:
                value = "********"
            table.add_row(
                option.name,
                value or "<empty>",
                option.kind,
                "yes" if option.required else "no",
                option.description,
            )
        self._say(table)
        encoding = self.app.current_transform("encoding")
        wrapper = self.app.current_transform("wrapper")
        self._say(
            f"[dim]encoding:[/dim] {encoding}   "
            f"[dim]wrapper:[/dim] {wrapper}"
        )

    async def _use(self, args: list[str]) -> None:
        if not args:
            raise HeapError("usage: use <slug>  (try 'show payloads')")
        slug = args[0]
        try:
            spec = self.app.registry.get(slug)
        except KeyError as exc:
            raise HeapError(f"unknown payload {slug!r}") from exc
        await self.app.load_spec(slug)
        self._say(
            f"[green]using[/green] {spec.slug} - {spec.name} "
            f"([dim]{spec.language}, {spec.platform_label}[/dim])"
        )
        self._show_options()

    def _set(self, args: list[str]) -> None:
        spec = self._current()
        if not args:
            self._show_options()
            return
        name = args[0].upper()
        option = spec.option(name)
        if len(args) == 1:
            self._say(
                f"{name} = {self.app.get_option(name)!r} "
                f"[dim](default: {option.default!r})[/dim]"
            )
            return
        value = " ".join(args[1:])
        clean = self.app.set_option(name, value)
        self._say(f"[green]set[/green] {name} = {clean!r}")

    def _unset(self, args: list[str]) -> None:
        spec = self._current()
        if not args:
            raise HeapError("usage: unset <OPT>")
        name = args[0].upper()
        option = spec.option(name)
        clean = self.app.set_option(name, option.default)
        self._say(f"[green]reset[/green] {name} = {clean!r}")

    def _info(self) -> None:
        spec = self._current()
        self._say(f"[bold]{spec.name}[/bold]  [dim]{spec.slug}[/dim]")
        self._say(spec.description)
        self._say(
            f"[dim]language:[/dim] {spec.language}   "
            f"[dim]platforms:[/dim] {spec.platform_label}   "
            f"[dim]danger:[/dim] {spec.danger}"
        )
        self._say(
            f"[dim]transport:[/dim] {spec.transport}   "
            f"[dim]reliability:[/dim] {spec.reliability}/5   "
            f"[dim]stealth:[/dim] {spec.stealth}/5   "
            f"[dim]interactive:[/dim] {'yes' if spec.interactive else 'no'}"
        )
        if spec.requires:
            self._say(
                f"[dim]requires:[/dim] {', '.join(spec.requires)}"
            )
        if spec.transport in {"tcp", "http"}:
            self._say(
                "[yellow]lab transport:[/yellow] use only on a network you control"
            )
        if spec.notes:
            self._say(f"[yellow]note:[/yellow] {spec.notes}")

    def _preview(self) -> None:
        self._current()
        self.app.refresh_preview()
        self.app.show_tab("tab-preview")
        self._say("[green]preview refreshed[/green]")

    async def _run_plugin(self, command: str, args: list[str]) -> None:
        handler, _help = self.app.plugin_commands[command]
        result = handler(self, args)
        if inspect.isawaitable(result):
            await result

    def _history(self) -> None:
        records = output.load_history(limit=15)
        if not records:
            self._say("[dim]no builds yet[/dim]")
            return
        table = _table("When", "Payload", "Transform", "Size", "File")
        for record in records:
            transform = record.get("wrapper") or record.get("encoding") or "none"
            table.add_row(
                str(record.get("created", ""))[:15].replace("T", " "),
                str(record.get("slug", "")),
                str(transform),
                output.format_size(int(record.get("size", 0) or 0)),
                str(record.get("file", "")).split("/")[-1],
            )
        self._say(table)
