"""Textual TUI for heaphasteus."""

from __future__ import annotations

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    RichLog,
    Select,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
    Tree,
)

from . import (
    builder,
    capabilities,
    composer,
    encoder,
    obfuscator,
    output,
    planner,
)
from .console import ConsoleSession
from .errors import HeapError
from .plugins import LoadedPlugins, bootstrap
from .specs import Option, PayloadSpec

_LEXERS = {
    "sh": "bash",
    "py": "python",
    "php": "php",
    "ps1": "powershell",
    "c": "c",
    "service": "ini",
    "bat": "batch",
    "txt": "text",
}

_DANGER = {"low": "green", "medium": "yellow", "high": "red"}

_COMPOSE_LEXERS = {
    "python": "python",
    "bash": "bash",
    "sh": "bash",
    "powershell": "powershell",
    "php": "php",
    "c": "c",
    "text": "text",
}


class HeapApp(App):
    """Payload workbench TUI."""

    CSS_PATH = "tui.tcss"
    TITLE = "heaphasteus"
    SUB_TITLE = "payload workbench"

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit"),
        Binding("ctrl+g", "generate", "Generate"),
        Binding("ctrl+r", "reset", "Reset"),
        Binding("ctrl+p", "console", "Console"),
    ]

    def __init__(
        self,
        registry=None,
        loaded: LoadedPlugins | None = None,
    ) -> None:
        super().__init__()
        if registry is None or loaded is None:
            registry, loaded = bootstrap()
        self.registry = registry
        self.loaded = loaded
        self.plugin_commands = loaded.commands
        self.session = ConsoleSession(self)
        self.current: PayloadSpec | None = None
        self.option_widgets: dict[str, object] = {}
        self.last_result = None
        self.plan_entries: list[planner.PlanEntry] = []
        self.compose_text = ""
        self.compose_recipe: composer.Recipe | None = None
        self._loading = False

    # -- layout -------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="body"):
            with Vertical(id="sidebar"):
                yield Static("PAYLOADS", id="sidebar-title")
                yield Input(placeholder="search modules...", id="search")
                yield Tree("modules", id="tree")
            with Vertical(id="main"):
                with TabbedContent(initial="tab-plan", id="tabs"):
                    with TabPane("Plan", id="tab-plan"):
                        with Vertical(id="plan-form"):
                            yield Static("TARGET PROFILE", classes="section-title")
                            with Horizontal(classes="plan-row"):
                                yield Select(
                                    [
                                        ("Linux", "linux"),
                                        ("macOS", "macos"),
                                        ("Windows", "windows"),
                                    ],
                                    value="linux",
                                    allow_blank=False,
                                    id="plan-os",
                                )
                                yield Select(
                                    [
                                        ("Reverse shell", "revshell"),
                                        ("Bind shell", "bindshell"),
                                        ("Execute", "exec"),
                                        ("Download", "download"),
                                        ("Persistence", "persistence"),
                                        ("Any", "any"),
                                    ],
                                    value="revshell",
                                    allow_blank=False,
                                    id="plan-intent",
                                )
                                yield Select(
                                    [
                                        ("Secure only", "secure"),
                                        ("Lab mode", "lab"),
                                    ],
                                    value="secure",
                                    allow_blank=False,
                                    id="plan-policy",
                                )
                            with Horizontal(classes="plan-row"):
                                yield Input(
                                    value="bash,python3",
                                    placeholder="interpreters",
                                    id="plan-interpreters",
                                )
                                yield Input(
                                    value="curl,wget,nc,openssl,crontab,systemd",
                                    placeholder="utilities",
                                    id="plan-utilities",
                                )
                                yield Input(
                                    value="https,tls",
                                    placeholder="egress",
                                    id="plan-egress",
                                )
                            with Horizontal(classes="plan-row"):
                                yield Input(
                                    value="127.0.0.1",
                                    placeholder="LHOST",
                                    id="plan-lhost",
                                )
                                yield Input(
                                    value="4444",
                                    placeholder="LPORT",
                                    type="integer",
                                    id="plan-lport",
                                )
                                yield Button(
                                    "Plan", id="btn-plan", variant="primary"
                                )
                                yield Button(
                                    "Load best",
                                    id="btn-plan-best",
                                    variant="success",
                                )
                            yield Static("", id="plan-summary", classes="muted")
                        yield DataTable(
                            id="plan-table",
                            zebra_stripes=True,
                            cursor_type="row",
                        )
                    with TabPane("Configure", id="tab-configure"):
                        yield Static("Select a payload", id="payload-title")
                        yield Static("", id="payload-meta")
                        yield Static("", id="payload-desc")
                        with Horizontal(id="selectors"):
                            yield Select(
                                [("none", "none")],
                                value="none",
                                allow_blank=False,
                                id="encoding",
                                tooltip="Transport representation (not executable)",
                            )
                            yield Select(
                                [("none", "none")],
                                value="none",
                                allow_blank=False,
                                id="wrapper",
                                tooltip="Executable launcher around the raw payload",
                            )
                        with VerticalScroll(id="options-scroll"):
                            yield Container(id="options-box")
                        with Horizontal(id="actions"):
                            yield Button(
                                "Generate", id="btn-generate", variant="success"
                            )
                            yield Button("Reset", id="btn-reset")
                    with TabPane("Compose", id="tab-compose"):
                        with Vertical(id="compose-form"):
                            yield Static(
                                "CAPABILITY RECIPE", classes="section-title"
                            )
                            with Horizontal(classes="compose-row"):
                                yield Select(
                                    [("Python", "python")],
                                    value="python",
                                    allow_blank=False,
                                    id="compose-language",
                                    tooltip="Language pack",
                                )
                                yield Select(
                                    [("none", "none")],
                                    value="none",
                                    allow_blank=False,
                                    id="compose-execution",
                                    tooltip="Execution primitive",
                                )
                                yield Select(
                                    [("none", "none")],
                                    value="none",
                                    allow_blank=False,
                                    id="compose-encryption",
                                    tooltip="Encryption primitive",
                                )
                            with Horizontal(classes="compose-row"):
                                yield Select(
                                    [("none", "none")],
                                    value="none",
                                    allow_blank=False,
                                    id="compose-transport",
                                    tooltip="Transport primitive",
                                )
                                yield Select(
                                    [("none", "none")],
                                    value="none",
                                    allow_blank=False,
                                    id="compose-packaging",
                                    tooltip="Packaging primitive",
                                )
                                yield Input(
                                    value="id",
                                    placeholder="payload",
                                    id="compose-payload",
                                )
                            with Horizontal(classes="compose-row"):
                                yield Input(
                                    value="127.0.0.1",
                                    placeholder="host",
                                    id="compose-host",
                                )
                                yield Input(
                                    value="4444",
                                    placeholder="port",
                                    type="integer",
                                    id="compose-port",
                                )
                                yield Input(
                                    value="",
                                    placeholder="key (optional)",
                                    password=True,
                                    id="compose-key",
                                )
                            with Horizontal(classes="compose-row"):
                                yield Button(
                                    "Render",
                                    id="btn-compose-render",
                                    variant="primary",
                                )
                                yield Button(
                                    "Save",
                                    id="btn-compose-save",
                                    variant="success",
                                )
                                yield Static(
                                    "", id="compose-summary", classes="muted"
                                )
                        yield TextArea(
                            "",
                            read_only=True,
                            id="compose-preview",
                            show_line_numbers=True,
                        )
                    with TabPane("Preview", id="tab-preview"):
                        yield TextArea(
                            "", read_only=True, id="preview", show_line_numbers=True
                        )
                        with Horizontal(id="preview-actions"):
                            yield Button("Copy", id="btn-copy")
                            yield Button(
                                "Generate", id="btn-generate-2", variant="success"
                            )
                    with TabPane("Console", id="tab-console"):
                        yield RichLog(
                            id="console-log", markup=True, wrap=True, max_lines=2000
                        )
                        yield Input(
                            placeholder=(
                                "help | show payloads | use revshell/bash | "
                                "set LHOST 10.0.0.5 | generate"
                            ),
                            id="console-input",
                        )
                    with TabPane("History", id="tab-history"):
                        yield DataTable(
                            id="history-table",
                            zebra_stripes=True,
                            cursor_type="row",
                        )
        yield Footer()

    # -- lifecycle ----------------------------------------------------------

    async def on_mount(self) -> None:
        self._loading = True
        try:
            self._populate_selectors()
            self._populate_compose()
            self.build_tree()
            self._setup_history()
            self._setup_plan_table()
            self.banner()
        finally:
            self._loading = False

        first = self.registry.all()[0]
        await self.load_spec(first.slug)
        self.run_plan()
        self.query_one("#tree", Tree).focus()

    def _populate_selectors(self) -> None:
        encoding = self.query_one("#encoding", Select)
        encoding.set_options(
            [(label, key) for key, label in encoder.ENCODERS.items()]
        )
        encoding.value = "none"

        wrapper = self.query_one("#wrapper", Select)
        wrapper.set_options(
            [(label, key) for key, label in obfuscator.WRAPPERS.items()]
        )
        wrapper.value = "none"

    def banner(self) -> None:
        self.log_console(
            "[bold green]HEAPHASTEUS[/bold green] [dim]v0.1.0[/dim]"
        )
        self.log_console(
            "[dim]payload workbench - type 'help' for commands[/dim]"
        )
        if self.loaded.count:
            self.log_console(f"[dim]plugins: {self.loaded.summary()}[/dim]")
        for error in self.loaded.errors:
            self.log_console(f"[yellow]plugin error:[/yellow] {error}")

    # -- module tree --------------------------------------------------------

    def build_tree(self, query: str = "") -> None:
        tree = self.query_one("#tree", Tree)
        tree.clear()
        tree.root.expand()

        groups: dict[str, list[PayloadSpec]] = {}
        for spec in self.registry.search(query):
            groups.setdefault(spec.category, []).append(spec)

        if not groups:
            tree.root.add_leaf("no matches")
            return

        for category in sorted(groups):
            branch = tree.root.add(
                f"{category.upper()} ({len(groups[category])})", expand=True
            )
            for spec in groups[category]:
                branch.add_leaf(spec.name, data=spec.slug)

    def set_search(self, query: str) -> None:
        self.query_one("#search", Input).value = query
        self.build_tree(query)

    @on(Input.Changed, "#search")
    def _search_changed(self, event: Input.Changed) -> None:
        self.build_tree(event.value)

    @on(Tree.NodeSelected, "#tree")
    async def _tree_selected(self, event: Tree.NodeSelected) -> None:
        slug = event.node.data
        if isinstance(slug, str):
            await self.load_spec(slug)

    # -- adaptive planner ---------------------------------------------------

    def _setup_plan_table(self) -> None:
        table = self.query_one("#plan-table", DataTable)
        if not table.columns:
            table.add_columns(
                "Rank", "Score", "Payload", "Transport", "Lang", "Why"
            )

    def _plan_select(self, widget_id: str) -> str:
        select = self.query_one(f"#{widget_id}", Select)
        value = select.value
        if value is Select.NULL or value is Select.BLANK or value is None:
            raise HeapError(f"select a value for {widget_id}")
        return str(value)

    def plan_profile(self) -> planner.TargetProfile:
        raw_port = self.query_one("#plan-lport", Input).value.strip() or "4444"
        try:
            lport = int(raw_port, 10)
        except ValueError as exc:
            raise HeapError("plan LPORT must be a number") from exc
        return planner.TargetProfile(
            os=self._plan_select("plan-os"),
            intent=self._plan_select("plan-intent"),
            secure_only=self._plan_select("plan-policy") == "secure",
            interpreters=planner.parse_csv(
                self.query_one("#plan-interpreters", Input).value
            ),
            utilities=planner.parse_csv(
                self.query_one("#plan-utilities", Input).value
            ),
            egress=planner.parse_csv(self.query_one("#plan-egress", Input).value),
            lhost=self.query_one("#plan-lhost", Input).value.strip(),
            lport=lport,
        )

    def run_plan(self) -> None:
        try:
            profile = self.plan_profile()
            entries = planner.plan(self.registry, profile)
        except HeapError as exc:
            self.notify(str(exc), severity="error", timeout=8)
            return

        self.plan_entries = entries
        table = self.query_one("#plan-table", DataTable)
        table.clear()
        summary = self.query_one("#plan-summary", Static)

        if not entries:
            table.add_row(
                "-", "-", "no matching techniques", "-", "-",
                "widen the profile or enable lab mode",
            )
            summary.update(
                "No techniques match. Add an interpreter/utility, allow egress, "
                "or switch to lab mode for tcp/http."
            )
            return

        for rank, entry in enumerate(entries, 1):
            table.add_row(
                str(rank),
                str(entry.score),
                entry.spec.slug,
                entry.spec.transport,
                entry.spec.language,
                "; ".join(entry.reasons[:4]),
                key=entry.spec.slug,
            )
        summary.update(
            f"{len(entries)} technique(s) · {profile.describe()} · "
            "select a row and press Enter to load it"
        )

    async def load_best_plan(self) -> None:
        self.run_plan()
        if not self.plan_entries:
            self.notify("No technique matches this profile", severity="warning")
            return
        try:
            profile = self.plan_profile()
        except HeapError as exc:
            self.notify(str(exc), severity="error")
            return
        entry = self.plan_entries[0]
        await self.load_spec(
            entry.spec.slug, values=planner.auto_fill(entry.spec, profile)
        )
        self.show_tab("tab-configure")
        self.notify(
            f"Loaded {entry.spec.slug} (score {entry.score})",
            severity="information",
        )

    # -- capability composer ------------------------------------------------

    def _populate_compose(self) -> None:
        packs = capabilities.list_packs()
        language = self.query_one("#compose-language", Select)
        language.set_options([(pack.name, pack.language) for pack in packs])
        languages = [pack.language for pack in packs]
        language.value = "python" if "python" in languages else languages[0]
        self._sync_compose_stages()

    def _compose_select(self, category: str) -> str:
        select = self.query_one(f"#compose-{category}", Select)
        value = select.value
        if value is Select.NULL or value is Select.BLANK or value is None:
            return "none"
        return str(value)

    def _sync_compose_stages(self) -> None:
        try:
            pack = capabilities.get_pack(self._compose_select("language"))
        except KeyError as exc:
            self.notify(str(exc), severity="error")
            return

        for category in capabilities.CATEGORIES:
            select = self.query_one(f"#compose-{category}", Select)
            current = self._compose_select(category)
            primitives = pack.by_category(category)
            options = [("<none>", "none")]
            for primitive in primitives:
                label = primitive.name
                if primitive.security != "standard":
                    label += f" [{primitive.security}]"
                options.append((label, primitive.key))
            select.set_options(options)
            keys = {primitive.key for primitive in primitives}
            if current in keys:
                select.value = current
            elif category == "execution" and primitives:
                select.value = primitives[0].key
            else:
                select.value = "none"
        self._update_compose_summary()

    def _compose_recipe(self) -> composer.Recipe:
        def stage(category: str) -> str | None:
            value = self._compose_select(category)
            return None if value == "none" else value

        raw_port = self.query_one("#compose-port", Input).value.strip() or "4444"
        try:
            port = int(raw_port, 10)
        except ValueError as exc:
            raise HeapError("compose port must be a number") from exc
        return composer.Recipe(
            language=self._compose_select("language"),
            execution=stage("execution"),
            encryption=stage("encryption"),
            transport=stage("transport"),
            packaging=stage("packaging"),
            payload=self.query_one("#compose-payload", Input).value.strip()
            or "id",
            host=self.query_one("#compose-host", Input).value.strip()
            or "127.0.0.1",
            port=port,
            key=self.query_one("#compose-key", Input).value,
        )

    def _update_compose_summary(self) -> None:
        try:
            recipe = self._compose_recipe()
        except HeapError:
            return
        try:
            summary = composer.summary(recipe)
            self.query_one("#compose-summary", Static).update(summary)
        except Exception:
            pass

    def render_compose(self, notify: bool = True) -> bool:
        try:
            recipe = self._compose_recipe()
            text = composer.render(recipe)
        except HeapError as exc:
            self.notify(str(exc), severity="error", timeout=8)
            return False

        self.compose_recipe = recipe
        self.compose_text = text
        area = self.query_one("#compose-preview", TextArea)
        area.load_text(text)
        try:
            area.language = _COMPOSE_LEXERS.get(recipe.language, "text")
        except Exception:
            pass
        self._update_compose_summary()
        if notify:
            self.notify("Recipe rendered", severity="information")
        return True

    def save_compose(self) -> None:
        if not self.render_compose(notify=False):
            return
        recipe = self.compose_recipe
        if recipe is None:
            return
        try:
            path = output.save_generated(
                self.compose_text,
                language=recipe.language,
                recipe=composer.summary(recipe),
                name=f"Composed {recipe.language} stager",
            )
        except HeapError as exc:
            self.notify(str(exc), severity="error", timeout=8)
            return

        self.notify(f"Saved {path.name}", severity="information")
        self.log_console(
            f"[green]composed[/green] {composer.summary(recipe)} -> {path}"
        )
        self.refresh_history()

    # -- payload selection --------------------------------------------------

    async def load_spec(
        self, slug: str, values: dict[str, str] | None = None
    ) -> None:
        try:
            spec = self.registry.get(slug)
        except KeyError:
            self.notify(f"unknown payload: {slug}", severity="error")
            return

        self.current = spec
        self._loading = True
        try:
            colour = _DANGER.get(spec.danger, "white")
            self.query_one("#payload-title", Static).update(
                f"{spec.name}  [dim]{spec.slug}[/dim]"
            )
            secure = spec.transport in planner.SECURE_TRANSPORTS
            transport_note = "secure" if secure else "lab transport"
            self.query_one("#payload-meta", Static).update(
                f"[{colour}]{spec.danger.upper()}[/]  ·  {spec.language}"
                f"  ·  {spec.platform_label}  ·  {spec.transport}"
                f" ({transport_note})  ·  R{spec.reliability}/S{spec.stealth}"
            )
            description = spec.description
            if not secure:
                description += (
                    "\n\n[yellow]Lab transport:[/yellow] this payload uses "
                    f"{spec.transport}. Use it only on a network you control."
                )
            if spec.requires:
                description += (
                    "\n[dim]target requirements: "
                    f"{', '.join(spec.requires)}[/dim]"
                )
            self.query_one("#payload-desc", Static).update(description)
            self._sync_transform_selectors(spec)
            await self._mount_options(spec)
            for name, value in (values or {}).items():
                try:
                    self.set_option(name, value)
                except HeapError:
                    continue
        finally:
            self._loading = False

        self.refresh_preview()

    def _sync_transform_selectors(self, spec: PayloadSpec) -> None:
        encoding = self.query_one("#encoding", Select)
        encoding.value = "none"
        encoding.disabled = False

        wrapper = self.query_one("#wrapper", Select)
        supported = obfuscator.supported_wrappers(spec.language)
        wrapper.set_options(
            [(obfuscator.WRAPPERS[name], name) for name in supported]
        )
        wrapper.value = "none"
        wrapper.disabled = len(supported) <= 1

    async def _mount_options(self, spec: PayloadSpec) -> None:
        box = self.query_one("#options-box", Container)
        await box.remove_children()
        self.option_widgets = {}

        rows = []
        for option in spec.options:
            widget = self._make_option_widget(option)
            self.option_widgets[option.name] = widget
            rows.append(
                Vertical(
                    Static(
                        f"[b]{option.name}[/b]  [dim]{option.description}[/dim]",
                        classes="opt-label",
                    ),
                    widget,
                    classes="opt-row",
                )
            )
        if not rows:
            rows.append(Static("This payload has no options.", classes="muted"))
        await box.mount_all(rows)

    def _make_option_widget(self, option: Option):
        widget_id = f"opt-{option.name}"
        if option.kind in {"choice", "bool"}:
            choices = list(option.choices) if option.kind == "choice" else [
                "true",
                "false",
            ]
            value = option.default if option.default in choices else choices[0]
            return Select(
                [(choice, choice) for choice in choices],
                value=value,
                allow_blank=False,
                id=widget_id,
                classes="opt-select",
                tooltip=option.description,
            )

        input_type = "integer" if option.kind in {"port", "int"} else "text"
        return Input(
            value=option.default,
            type=input_type,
            id=widget_id,
            classes="opt-input",
            password=option.secret,
            tooltip=option.description,
        )

    # -- option access ------------------------------------------------------

    def collect_values(self) -> dict[str, str]:
        spec = self.current
        if spec is None:
            raise HeapError("no payload selected")

        values: dict[str, str] = {}
        for option in spec.options:
            widget = self.option_widgets.get(option.name)
            if isinstance(widget, Select):
                raw = widget.value
                if raw is Select.NULL or raw is Select.BLANK or raw is None:
                    value = ""
                else:
                    value = str(raw)
            elif isinstance(widget, Input):
                value = widget.value
            else:
                value = option.default
            values[option.name] = value
        return values

    def get_option(self, name: str) -> str:
        return self.collect_values().get(name.upper(), "")

    def set_option(self, name: str, value: str) -> str:
        spec = self.current
        if spec is None:
            raise HeapError("no payload selected")
        option = spec.option(name.upper())
        clean = option.normalize(value)
        widget = self.option_widgets.get(option.name)
        if isinstance(widget, Input):
            widget.value = clean
        elif isinstance(widget, Select):
            try:
                widget.value = clean
            except Exception as exc:
                raise HeapError(
                    f"cannot set {option.name}: {exc}"
                ) from exc
        else:
            raise HeapError(f"cannot set {option.name}")
        self.refresh_preview()
        return clean

    def current_transform(self, which: str) -> str:
        return self._select_value(which)

    def _select_value(self, selector_id: str) -> str:
        select = self.query_one(f"#{selector_id}", Select)
        value = select.value
        if value is Select.NULL or value is Select.BLANK or value is None:
            return "none"
        return str(value)

    # -- preview / generate -------------------------------------------------

    def refresh_preview(self) -> None:
        if self.current is None:
            return
        try:
            result = builder.build(
                self.current,
                self.collect_values(),
                encoding=self._select_value("encoding"),
                wrapper=self._select_value("wrapper"),
                registry=self.registry,
            )
        except HeapError as exc:
            self.set_preview(f"# {exc}\n", None)
            return
        self.set_preview(result.text, self.current.extension)

    def set_preview(self, text: str, extension: str | None) -> None:
        try:
            area = self.query_one("#preview", TextArea)
        except Exception:
            return
        area.load_text(text)
        lexer = _LEXERS.get((extension or "").lstrip("."))
        try:
            area.language = lexer
        except Exception:
            pass

    async def generate(self) -> None:
        if self.current is None:
            self.notify("Select a payload first", severity="warning")
            return
        try:
            result = builder.build(
                self.current,
                self.collect_values(),
                encoding=self._select_value("encoding"),
                wrapper=self._select_value("wrapper"),
                registry=self.registry,
            )
            path = output.save(result)
        except HeapError as exc:
            self.notify(str(exc), severity="error", timeout=8)
            self.log_console(f"[red]error:[/red] {exc}")
            return

        self.last_result = result
        self.set_preview(result.text, self.current.extension)
        self.show_tab("tab-preview")
        self.notify(f"Saved {path.name}", severity="information")
        self.log_console(f"[green]generated[/green] {result.slug} -> {path}")
        if result.hint:
            self.log_console(f"[dim]hint:[/dim] {result.hint}")
        self.refresh_history()

    async def reset_options(self) -> None:
        if self.current is not None:
            await self.load_spec(self.current.slug)

    def show_tab(self, tab_id: str) -> None:
        self.query_one("#tabs", TabbedContent).active = tab_id

    # -- history / console --------------------------------------------------

    def _setup_history(self) -> None:
        table = self.query_one("#history-table", DataTable)
        if not table.columns:
            table.add_columns("When", "Payload", "Transform", "Size", "File")
        self.refresh_history()

    def refresh_history(self) -> None:
        table = self.query_one("#history-table", DataTable)
        table.clear()
        records = output.load_history(limit=100)
        if not records:
            table.add_row("-", "-", "-", "-", "no builds yet")
            return
        for record in records:
            wrapper = str(record.get("wrapper") or "none")
            encoding = str(record.get("encoding") or "none")
            transform = wrapper if wrapper != "none" else encoding
            table.add_row(
                str(record.get("created", ""))[:15].replace("T", " "),
                str(record.get("slug", "")),
                transform,
                output.format_size(int(record.get("size", 0) or 0)),
                str(record.get("file", "")).split("/")[-1],
            )

    def log_console(self, content) -> None:
        try:
            self.query_one("#console-log", RichLog).write(content)
        except Exception:
            pass

    def clear_console(self) -> None:
        try:
            self.query_one("#console-log", RichLog).clear()
        except Exception:
            pass

    @on(Input.Submitted, "#console-input")
    async def _console_submitted(self, event: Input.Submitted) -> None:
        line = event.value.strip()
        event.input.value = ""
        if not line:
            return
        self.log_console(f"[bold cyan]heap>[/bold cyan] {line}")
        try:
            await self.session.execute(line)
        except HeapError as exc:
            self.log_console(f"[red]{exc}[/red]")
        except Exception as exc:  # keep the TUI alive on unexpected failures
            self.log_console(f"[red]{type(exc).__name__}: {exc}[/red]")

    # -- event handlers -----------------------------------------------------

    @on(Input.Changed)
    def _option_input_changed(self, event: Input.Changed) -> None:
        if self._loading:
            return
        if event.input.has_class("opt-input"):
            self.refresh_preview()
        elif event.input.id and event.input.id.startswith("compose-"):
            self._update_compose_summary()

    @on(Select.Changed)
    def _select_changed(self, event: Select.Changed) -> None:
        if self._loading:
            return
        if event.select.id in {"encoding", "wrapper"}:
            self._enforce_transform(event.select.id)
            self.refresh_preview()
        elif event.select.has_class("opt-select"):
            self.refresh_preview()
        elif event.select.id == "compose-language":
            self._sync_compose_stages()
        elif event.select.id and event.select.id.startswith("compose-"):
            self._update_compose_summary()

    def _enforce_transform(self, changed: str) -> None:
        if self._select_value(changed) == "none":
            return
        other = "wrapper" if changed == "encoding" else "encoding"
        if self._select_value(other) == "none":
            return
        self._loading = True
        try:
            self.query_one(f"#{other}", Select).value = "none"
        finally:
            self._loading = False

    @on(Button.Pressed, "#btn-generate")
    @on(Button.Pressed, "#btn-generate-2")
    def _generate_pressed(self) -> None:
        self.run_worker(self.generate(), exclusive=True, group="generate")

    @on(Button.Pressed, "#btn-reset")
    def _reset_pressed(self) -> None:
        self.run_worker(self.reset_options())

    @on(Button.Pressed, "#btn-plan")
    def _plan_pressed(self) -> None:
        self.run_plan()

    @on(Button.Pressed, "#btn-compose-render")
    def _compose_render_pressed(self) -> None:
        self.render_compose()

    @on(Button.Pressed, "#btn-compose-save")
    def _compose_save_pressed(self) -> None:
        self.save_compose()

    @on(Button.Pressed, "#btn-plan-best")
    def _plan_best_pressed(self) -> None:
        self.run_worker(self.load_best_plan(), exclusive=True, group="plan")

    @on(DataTable.RowSelected, "#plan-table")
    async def _plan_row_selected(self, event: DataTable.RowSelected) -> None:
        key = event.row_key.value if event.row_key else None
        if not key:
            return
        slug = str(key)
        if slug == "-":
            return
        try:
            profile = self.plan_profile()
            spec = self.registry.get(slug)
        except (HeapError, KeyError) as exc:
            self.notify(str(exc), severity="error")
            return
        await self.load_spec(spec.slug, values=planner.auto_fill(spec, profile))
        self.show_tab("tab-configure")
        self.notify(f"Loaded {spec.slug}", severity="information")

    @on(Button.Pressed, "#btn-copy")
    def _copy_pressed(self) -> None:
        area = self.query_one("#preview", TextArea)
        self.copy_to_clipboard(area.text)
        self.notify("Preview copied to clipboard")

    # -- actions ------------------------------------------------------------

    def action_generate(self) -> None:
        self.run_worker(self.generate(), exclusive=True, group="generate")

    def action_reset(self) -> None:
        self.run_worker(self.reset_options())

    def action_console(self) -> None:
        self.show_tab("tab-console")
        self.query_one("#console-input", Input).focus()
