# heaphasteus plugins

Plugins are Python files discovered from:

- `plugins/` (project-local)
- `~/.config/heaphasteus/plugins` (user-local)

Each plugin exports `register(api)`.  The API is intentionally small:

```python
def register(api):
    # Add a payload spec.  Use "inline_template" to avoid touching core files.
    api.add_payload({
        "slug": "exec/mytool",
        "name": "My Tool Runner",
        "category": "exec",
        "description": "Runs my tool.",
        "inline_template": "mytool --target {{TARGET}}",
        "language": "bash",
        "extension": "sh",
        "platforms": ["linux"],
        "danger": "high",
        "transport": "local",
        "requires": ["mytool"],
        "options": [
            {"name": "TARGET", "description": "Target", "default": "localhost", "kind": "host"},
        ],
    })

    # Add a language pack for the interactive composer.
    api.add_language_pack(pack)

    # Add a command available in the TUI console and interactive mode.
    api.add_command("mycmd", handler, "help text")
```

## Command handlers

```python
def handler(session, args):
    session.say("hello from my plugin")
```

The session is either `modules.console.ConsoleSession` (TUI) or
`modules.interactive.InteractiveSession`.  Both expose `say()`.  The TUI
session exposes `session.app`; the interactive session exposes
`session.recipe` and `session.pack`.

Handlers may be `async def`; both front-ends await them.

## Inline templates

`inline_template` uses the same `{{OPTION}}` placeholders as file templates.
Every placeholder must be declared in `options`, and every declared option must
be used.

## Language packs

See `modules/capabilities.py` for the `Primitive` and `LanguagePack` dataclasses.
A pack with `renderer="generic"` gets a scaffold; a dedicated renderer can be
added to `modules/composer.py`.

## Safety and authorization

Plugins run with the same privileges as heaphasteus. Only load plugins you
trust. Use this project only on systems you own or have explicit written
permission to test; see [../docs/AUTHORIZED.md](../docs/AUTHORIZED.md). Do not
publish plugins that add credential theft, target discovery, or unattended
exploitation helpers.
