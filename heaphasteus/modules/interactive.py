"""Interactive capability composer.

Run with ``heaphasteus.py --interactive``.  Select a language, add primitives
to a recipe, render the resulting code, and save it to ``payloads/``.
"""

from __future__ import annotations

import asyncio
import inspect
import shlex

from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table

from . import capabilities, composer, output
from .capabilities import CATEGORIES
from .composer import Recipe
from .errors import BuildError, HeapError
from .plugins import LoadedPlugins

HELP = """\
[bold]Recipe commands[/bold]
  languages                 list language packs
  use <language>            switch language pack
  caps [category]           list primitives (execution/encryption/transport/packaging)
  add <category> <key>      add a primitive to the recipe
  remove <category>         clear a stage
  clear                     clear the whole recipe
  recipe                    show the current recipe
  payload <text>            set the payload body (default: id)
  host <host>               set the destination host
  port <port>               set the destination port
  key <text>                set the shared key for hmac/stream-hmac
  render                    render the recipe and show the code
  save                      render and save to payloads/
  status                    show recipe and plugin status
  plugins                   list loaded plugins and errors
  commands                  list plugin commands
  help                      show this help
  exit | quit               leave interactive mode
"""


def _table(*columns: str) -> Table:
    table = Table(show_header=True, header_style="bold cyan", box=None, pad_edge=False)
    for column in columns:
        table.add_column(column)
    return table


class InteractiveSession:
    """A small REPL around :mod:`modules.composer`."""

    def __init__(
        self,
        registry,
        loaded: LoadedPlugins,
        console: Console | None = None,
    ) -> None:
        self.registry = registry
        self.plugins = loaded
        self.console = console or Console()
        self.recipe = Recipe()
        self.pack = capabilities.get_pack(self.recipe.language)
        self.last_code = ""
        self.running = True

    # -- output -------------------------------------------------------------

    def say(self, content="") -> None:
        self.console.print(content)

    def prompt(self) -> str:
        # Escape the brackets so Rich does not treat the language as markup.
        return f"heaphasteus\\[{self.recipe.language}]> "

    # -- loop ---------------------------------------------------------------

    def run(self) -> None:
        self.banner()
        while self.running:
            try:
                line = self.console.input(self.prompt())
            except (EOFError, KeyboardInterrupt):
                self.say("\n[dim]bye[/dim]")
                return
            if not line.strip():
                continue
            try:
                self.execute(line)
            except HeapError as exc:
                self.say(f"[red]{exc}[/red]")
            except Exception as exc:  # keep the REPL alive
                self.say(f"[red]{type(exc).__name__}: {exc}[/red]")

    def banner(self) -> None:
        self.say("[bold green]HEAPHASTEUS[/bold green] [dim]interactive composer[/dim]")
        self.say(
            f"language pack: [bold]{self.pack.name}[/bold] "
            f"([dim]{self.pack.version}[/dim])"
        )
        if self.pack.notes:
            self.say(f"[dim]{self.pack.notes}[/dim]")
        self.say(
            f"[dim]plugins: {self.plugins.summary()} - type 'help' for commands[/dim]"
        )
        for error in self.plugins.errors:
            self.say(f"[yellow]plugin error:[/yellow] {error}")

    # -- dispatch -----------------------------------------------------------

    def execute(self, line: str) -> None:
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            raise HeapError(f"parse error: {exc}") from exc
        if not parts:
            return

        command = parts[0].lower()
        args = parts[1:]

        if command in {"help", "?"}:
            self.say(HELP)
        elif command == "languages":
            self._languages()
        elif command == "use":
            self._use(args)
        elif command in {"caps", "capabilities"}:
            self._caps(args)
        elif command == "add":
            self._add(args)
        elif command == "remove":
            self._remove(args)
        elif command == "clear":
            self._clear()
        elif command == "recipe":
            self._recipe()
        elif command == "payload":
            self._payload(args)
        elif command == "host":
            self._host(args)
        elif command == "port":
            self._port(args)
        elif command == "key":
            self._key(args)
        elif command == "render":
            self._render()
        elif command == "save":
            self._save()
        elif command == "status":
            self._status()
        elif command == "plugins":
            self._plugins()
        elif command == "commands":
            self._plugin_commands()
        elif command in {"exit", "quit"}:
            self.running = False
            self.say("[dim]bye[/dim]")
        elif command in self.plugins.commands:
            self._run_plugin(command, args)
        else:
            raise HeapError(f"unknown command {command!r} - type 'help'")

    # -- commands -----------------------------------------------------------

    def _languages(self) -> None:
        table = _table("Language", "Pack", "Version", "Primitives")
        for pack in capabilities.list_packs():
            table.add_row(
                pack.language, pack.name, pack.version, str(len(pack.primitives))
            )
        self.say(table)

    def _use(self, args: list[str]) -> None:
        if not args:
            raise HeapError("usage: use <language>  (try 'languages')")
        language = args[0].lower()
        try:
            pack = capabilities.get_pack(language)
        except KeyError as exc:
            raise HeapError(f"unknown language pack {language!r}") from exc

        old = self.recipe
        new = Recipe(
            language=language,
            execution=None,
            encryption=None,
            transport=None,
            packaging=None,
            payload=old.payload,
            host=old.host,
            port=old.port,
            key=old.key,
        )
        for category in CATEGORIES:
            key = getattr(old, category)
            if not key:
                continue
            try:
                primitive = pack.get(key)
            except KeyError:
                continue
            if primitive.category == category:
                setattr(new, category, key)
        self.recipe = new
        self.pack = pack
        self.last_code = ""
        self.say(
            f"[green]using[/green] {pack.language} - {pack.name} "
            f"([dim]{pack.version}[/dim])"
        )
        if pack.notes:
            self.say(f"[dim]{pack.notes}[/dim]")

    def _caps(self, args: list[str]) -> None:
        category = args[0].lower() if args else None
        if category and category not in CATEGORIES:
            raise HeapError(f"category must be one of: {', '.join(CATEGORIES)}")
        primitives = self.pack.by_category(category)
        if not primitives:
            self.say("[dim]no primitives[/dim]")
            return
        table = _table("Key", "Name", "Security", "Description")
        for primitive in primitives:
            table.add_row(
                primitive.key,
                primitive.name,
                primitive.security,
                primitive.description,
            )
        self.say(table)

    def _add(self, args: list[str]) -> None:
        if len(args) != 2:
            raise HeapError("usage: add <category> <key>")
        category, key = args[0].lower(), args[1]
        if category not in CATEGORIES:
            raise HeapError(f"category must be one of: {', '.join(CATEGORIES)}")
        try:
            primitive = self.pack.get(key)
        except KeyError as exc:
            raise HeapError(
                f"{self.pack.language} has no primitive {key!r}"
            ) from exc
        if primitive.category != category:
            raise HeapError(
                f"{key!r} is a {primitive.category} primitive, not {category}"
            )
        setattr(self.recipe, category, key)
        self.last_code = ""
        self.say(f"[green]added[/green] {category}={key} ({primitive.name})")
        if primitive.notes:
            self.say(f"[yellow]note:[/yellow] {primitive.notes}")

    def _remove(self, args: list[str]) -> None:
        if len(args) != 1:
            raise HeapError("usage: remove <category>")
        category = args[0].lower()
        if category not in CATEGORIES:
            raise HeapError(f"category must be one of: {', '.join(CATEGORIES)}")
        setattr(self.recipe, category, None)
        self.last_code = ""
        self.say(f"[green]removed[/green] {category}")

    def _clear(self) -> None:
        self.recipe = Recipe(
            language=self.recipe.language,
            execution=None,
            encryption=None,
            transport=None,
            packaging=None,
            payload=self.recipe.payload,
            host=self.recipe.host,
            port=self.recipe.port,
            key=self.recipe.key,
        )
        self.last_code = ""
        self.say("[green]recipe cleared[/green]")

    def _recipe(self) -> None:
        table = _table("Stage", "Primitive", "Security", "Notes")
        for category in CATEGORIES:
            key = getattr(self.recipe, category)
            if not key:
                table.add_row(category, "<none>", "", "")
                continue
            primitive = self.pack.get(key)
            table.add_row(
                category,
                f"{primitive.key} - {primitive.name}",
                primitive.security,
                primitive.notes,
            )
        self.say(table)
        self.say(
            f"[dim]payload={self.recipe.payload!r}  "
            f"host={self.recipe.host}  port={self.recipe.port}[/dim]"
        )

    def _payload(self, args: list[str]) -> None:
        if not args:
            self.say(f"payload = {self.recipe.payload!r}")
            return
        self.recipe.payload = " ".join(args)
        self.last_code = ""
        self.say(f"[green]payload[/green] = {self.recipe.payload!r}")

    def _host(self, args: list[str]) -> None:
        if len(args) != 1:
            raise HeapError("usage: host <host>")
        self.recipe.host = args[0]
        self.last_code = ""
        self.say(f"[green]host[/green] = {self.recipe.host}")

    def _port(self, args: list[str]) -> None:
        if len(args) != 1:
            raise HeapError("usage: port <port>")
        try:
            port = int(args[0], 10)
        except ValueError as exc:
            raise HeapError("port must be an integer") from exc
        if not 1 <= port <= 65535:
            raise HeapError("port must be between 1 and 65535")
        self.recipe.port = port
        self.last_code = ""
        self.say(f"[green]port[/green] = {self.recipe.port}")

    def _key(self, args: list[str]) -> None:
        if not args:
            self.say(f"key = {self.recipe.key!r}")
            return
        self.recipe.key = " ".join(args)
        self.last_code = ""
        self.say("[green]key updated[/green]")

    def _render(self) -> None:
        try:
            code = composer.render(self.recipe)
        except BuildError as exc:
            raise HeapError(str(exc)) from exc
        self.last_code = code
        lexer = "python" if self.pack.renderer == "python" else "text"
        self.say(
            f"[dim]{composer.summary(self.recipe)}  "
            f"({len(code)} bytes)[/dim]"
        )
        self.say(Syntax(code, lexer, line_numbers=True, word_wrap=False))

    def _save(self) -> None:
        if not self.last_code:
            self._render()
        try:
            path = output.save_generated(
                self.last_code,
                language=self.recipe.language,
                recipe=composer.summary(self.recipe),
                name=f"Composed {self.recipe.language} payload",
            )
        except HeapError as exc:
            raise HeapError(str(exc)) from exc
        self.say(f"[green]saved[/green] {path}")

    def _status(self) -> None:
        self.say(f"[bold]{composer.summary(self.recipe)}[/bold]")
        self.say(
            f"[dim]payload={self.recipe.payload!r}  "
            f"host={self.recipe.host}  port={self.recipe.port}  "
            f"plugins={self.plugins.summary()}[/dim]"
        )

    def _plugins(self) -> None:
        if not self.plugins.plugins:
            self.say("[dim]no plugins loaded[/dim]")
            return
        table = _table("Plugin", "Path", "Payloads", "Packs", "Commands")
        for api in self.plugins.plugins:
            table.add_row(
                api.name,
                str(api.path),
                str(len(api.payload_specs)),
                str(len(api.language_packs)),
                str(len(api.commands)),
            )
        self.say(table)
        for error in self.plugins.errors:
            self.say(f"[yellow]error:[/yellow] {error}")

    def _plugin_commands(self) -> None:
        if not self.plugins.commands:
            self.say("[dim]no plugin commands[/dim]")
            return
        table = _table("Command", "Help")
        for name, (_handler, help_text) in sorted(self.plugins.commands.items()):
            table.add_row(name, help_text or "no help")
        self.say(table)

    def _run_plugin(self, command: str, args: list[str]) -> None:
        handler, _help = self.plugins.commands[command]
        result = handler(self, args)
        if inspect.isawaitable(result):
            asyncio.run(result)
