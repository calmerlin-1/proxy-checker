# heaphasteus

A payload workbench for **authorized security testing and lab use**. It combines a
Metasploit-style module browser with a Textual TUI, a CLI, an interactive capability
composer, and a plugin system.

> Use only against systems you own or have explicit written permission to test.

## Status

Working now:

- 22 built-in payloads across `revshell`, `bindshell`, `exec`, `download`, and
  `persistence` (23 with the example plugin)
- Adaptive planner / smart queue: target profile -> ranked techniques with
  reasons, plus `Load best` and auto-fill for LHOST/LPORT/URL
- TUI with **Plan**, **Configure**, **Compose**, **Preview**, **Console**, and
  **History** tabs
- Secure-by-default policy: `tcp` and `http` techniques are excluded unless
  lab mode is explicitly enabled
- TLS reverse shells for Python, Bash, and PowerShell, with certificate
  verification on by default
- HTTPS download defaults (`curl --proto '=https'`, `wget --https-only`)
- Encoders: `base64`, `hex`, `url`, `gzip+base64`
- Wrappers: `b64-exec`, `py-zlib`, `ps-encoded`
- CLI generation and planning: `--set`, `--encoding`, `--wrapper`, `--plan`,
  `--auto`, `--lab`, `--no-save`
- Interactive capability composer (`-i`) with per-language primitives
- Plugin system (payloads, language packs, commands, inline templates)
- Build manifest + history in `output/manifest.json`
- 25 stdlib `unittest` tests, including headless TUI smoke tests

In progress (see `docs/ROADMAP.md`):

- packaging and encryption stages in the main payload builder (the composer
  already exposes these primitives)
- SSH transport option
- more language packs (Ruby, Perl, Node, Go, Rust, Java)

## Install

```bash
cd tools/heaphasteus
python3 -m pip install -r requirements.txt
```

## Launch

```bash
# TUI
python3 heaphasteus.py

# list payloads
python3 heaphasteus.py --list

# build one
python3 heaphasteus.py --generate revshell/python \
  --set LHOST=10.0.0.5 --set LPORT=4444

# print instead of saving
python3 heaphasteus.py --generate revshell/bash \
  --set LHOST=10.0.0.5 --set LPORT=4444 --no-save

# rank techniques for a target profile (secure-only by default)
python3 heaphasteus.py --plan --os linux --intent revshell \
  --interpreters bash,python3 --utilities curl,openssl \
  --egress https,tls --lhost 10.0.0.5 --lport 4444

# build the top-ranked technique
python3 heaphasteus.py --auto --intent revshell \
  --lhost 10.0.0.5 --lport 4444

# lab mode allows tcp/http; auto-fill also disables TLS verification
python3 heaphasteus.py --auto --lab --intent revshell \
  --lhost 10.0.0.5 --lport 4444

# interactive capability composer
python3 heaphasteus.py -i

# compose from a recipe (inline JSON or @FILE), print without saving
python3 heaphasteus.py --recipe \
  '{"execution":"inmem","packaging":"zip","payload":"print(1)"}' --no-save

# compose from a recipe file and save under payloads/
python3 heaphasteus.py --recipe @recipe.json

# show loaded plugins
python3 heaphasteus.py --plugins
```

Generated payloads land in `payloads/`; metadata is appended to
`output/manifest.json`.

## TUI

- **Plan** — target profile form, ranked techniques with score/reasons, `Load best`
- **Configure** — payload info, options, encoder/wrapper selectors, Generate/Reset
- **Compose** — language pack + execution/encryption/transport/packaging
  selects, Render/Save
- **Preview** — rendered payload with syntax highlighting, Copy button
- **Console** — Metasploit-style commands:
  `help`, `show payloads`, `show options`, `show languages`, `use <slug>`,
  `set <OPT> <value>`, `unset <OPT>`, `plan`, `profile`, `auto`, `compose`,
  `preview`, `generate`, `history`, `search`, `plugins`
- **History** — recent builds from the manifest
- Keys: `Ctrl+G` generate, `Ctrl+R` reset, `Ctrl+P` console, `Ctrl+Q` quit

## Adaptive planner

The Plan tab (and `--plan`) filters and ranks techniques for a target profile:

```text
target: linux/any intent=revshell secure-only interpreters=bash,python3 ...
SCORE  PAYLOAD                        TRANSPORT LANG        WHY
136  revshell/python-tls          tls     python      intent revshell; reliability 4/5; stealth 3/5
133  revshell/bash-tls            tls     bash        intent revshell; reliability 4/5; stealth 3/5
```

Scoring considers intent match, reliability, stealth, secure transport, native
interpreter availability, platform fit, interactivity, and target dependencies.
Every entry shows why it scored the way it did. `Load best` / `--auto` fills
LHOST, LPORT, URL, and TLS verification from the profile, then loads the payload
for manual review before generation.

`secure-only` is the default: `tcp` and `http` techniques are excluded. Enable
**Lab mode** in the Plan tab or pass `--lab` to include them. TLS payloads verify
certificates by default; lab auto-fill sets `VERIFY=false` and clears
`S_CLIENT_OPTS` so self-signed lab listeners work.

## Interactive composer

```text
$ python3 heaphasteus.py -i
heaphasteus[python]> languages
heaphasteus[python]> use python
heaphasteus[python]> caps execution
heaphasteus[python]> add execution subprocess
heaphasteus[python]> add encryption stream-hmac
heaphasteus[python]> add transport ssl-socket
heaphasteus[python]> add packaging zip
heaphasteus[python]> payload id
heaphasteus[python]> host 10.0.0.5
heaphasteus[python]> port 4444
heaphasteus[python]> render
heaphasteus[python]> save
```

The Python pack covers:

| Stage | Primitives |
|---|---|
| execution | `subprocess`, `os-exec`, `memfd`, `inmem` |
| encryption | `hashlib`, `hmac`, `secrets`, `ssl`, `stream-hmac` |
| transport | `socket`, `ssl-socket`, `http`, `asyncio`, `smtp` |
| packaging | `zip`, `tar`, `compress`, `zipimport`, `serialize` |

The Python renderer emits a complete target-side stager. Other language packs get
a scaffold with the selected snippets until a dedicated renderer is added.

## Tests

```bash
python3 -m unittest discover -v
```

The suite covers registry loading, every payload template, Python compilation,
encoders/wrappers, planner filtering/scoring, composer output, manifest writes,
plugin loading, and headless TUI smoke tests for Plan, Compose, and Console.

## Plugins

Drop a `.py` file in `plugins/` or `~/.config/heaphasteus/plugins`. A plugin
exports `register(api)` and can add payload specs (including inline templates),
language packs, and commands. See `plugins/README.md` and
`plugins/example_capabilities.py`.

## Layout

```text
heaphasteus/
  heaphasteus.py          # TUI + CLI entry point
  modules/
    specs.py              # PayloadSpec / Option models
    specs.json            # built-in payload catalog
    loader.py             # discovery + validation
    renderer.py           # {{OPTION}} substitution
    builder.py            # render -> encode/wrap -> BuildResult
    encoder.py            # base64 / hex / url / gzip+base64
    obfuscator.py         # b64-exec / py-zlib / ps-encoded
    output.py             # payloads/ + manifest
    capabilities.py       # per-language primitive catalog
    composer.py           # recipe -> generated code
    interactive.py        # REPL composer
    planner.py            # target profile -> ranked techniques
    plugins.py            # plugin discovery
    tui.py / tui.tcss     # Textual app
    console.py            # TUI command console
    templates/            # payload templates
  plugins/                # project-local plugins
  tests/                  # unittest suite + headless TUI tests
  payloads/               # generated output
  output/manifest.json    # build history
```

## Safety

This project generates dual-use security tooling. It is intended for authorized
penetration tests, red-team labs, CTFs, and research on systems you control.
Do not use it to access systems without permission. See
[docs/AUTHORIZED.md](docs/AUTHORIZED.md) for the full operating boundaries.

The planner is secure-by-default, but manual selection still allows lab-only
transports. TLS payloads verify certificates unless you explicitly set
`VERIFY=false` or clear `S_CLIENT_OPTS`; use that only for self-signed lab
listeners you control. Encoders are transport representations, not a crypter or
an AV-evasion guarantee.
