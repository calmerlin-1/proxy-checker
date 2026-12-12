#!/usr/bin/env python3
"""heaphasteus - payload workbench.

Run without arguments to launch the TUI.  CLI modes are available for scripting:

    heaphasteus.py --list
    heaphasteus.py --generate revshell/bash --set LHOST=10.0.0.5 --set LPORT=4444
    heaphasteus.py --generate revshell/python --wrapper b64-exec --no-save
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _parse_sets(pairs: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"error: --set expects KEY=VALUE, got {pair!r}")
        key, value = pair.split("=", 1)
        key = key.strip().upper()
        if not key:
            raise SystemExit(f"error: empty option name in {pair!r}")
        values[key] = value
    return values


def _list_payloads(registry, query: str, as_json: bool) -> int:
    specs = registry.search(query)
    if as_json:
        print(json.dumps([asdict(spec) for spec in specs], indent=2))
        return 0
    if not specs:
        print("no payloads matched")
        return 1
    print(f"{'SLUG':30} {'NAME':34} {'LANG':11} {'PLATFORMS':18} DANGER")
    print("-" * 104)
    for spec in specs:
        print(
            f"{spec.slug:30} {spec.name:34} {spec.language:11} "
            f"{spec.platform_label:18} {spec.danger}"
        )
    print(f"\n{len(specs)} payload(s)")
    return 0


def _build_payload(spec, values, args, registry) -> int:
    from modules import builder, output
    from modules.errors import HeapError

    try:
        result = builder.build(
            spec,
            values,
            encoding=args.encoding,
            wrapper=args.wrapper,
            registry=registry,
        )
    except HeapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.no_save:
        print(result.text, end="" if result.text.endswith("\n") else "\n")
        return 0

    try:
        path = output.save(result)
    except HeapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"saved: {path}")
    print(f"sha256: {result.sha256}")
    if result.hint:
        print(f"hint: {result.hint}")
    return 0


def _generate(args, registry) -> int:
    try:
        spec = registry.get(args.generate)
    except KeyError:
        print(f"error: unknown payload {args.generate!r}", file=sys.stderr)
        return 2

    values = spec.defaults()
    values.update(_parse_sets(args.sets))
    return _build_payload(spec, values, args, registry)


def _profile_from_args(args):
    from modules import planner

    return planner.TargetProfile(
        os=args.target_os,
        intent=args.intent,
        secure_only=not args.lab,
        interpreters=planner.parse_csv(args.interpreters),
        utilities=planner.parse_csv(args.utilities),
        egress=planner.parse_csv(args.egress),
        lhost=args.lhost,
        lport=args.lport,
    )


def _load_recipe(raw: str) -> dict:
    if raw.startswith("@"):
        text = Path(raw[1:]).read_text(encoding="utf-8")
    else:
        text = raw
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid recipe JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("recipe must be a JSON object")
    return data


def _recipe(args) -> int:
    from modules import composer, output
    from modules.errors import HeapError

    allowed = {
        "language",
        "execution",
        "encryption",
        "transport",
        "packaging",
        "payload",
        "host",
        "port",
        "key",
    }
    try:
        data = _load_recipe(args.recipe)
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError(
                f"unknown recipe field(s): {', '.join(unknown)}"
            )

        def stage(name: str) -> str | None:
            value = data.get(name)
            if value is None:
                return None
            if not isinstance(value, str):
                raise ValueError(f"{name} must be a string or null")
            return value or None

        port = data.get("port", 4444)
        if not isinstance(port, int) or isinstance(port, bool):
            raise ValueError("port must be an integer")
        recipe = composer.Recipe(
            language=str(data.get("language", "python")),
            execution=stage("execution"),
            encryption=stage("encryption"),
            transport=stage("transport"),
            packaging=stage("packaging"),
            payload=str(data.get("payload", "id")),
            host=str(data.get("host", "127.0.0.1")),
            port=port,
            key=str(data.get("key", "")),
        )
        text = composer.render(recipe)
    except (HeapError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.no_save:
        print(text, end="" if text.endswith("\n") else "\n")
        return 0

    try:
        path = output.save_generated(
            text,
            language=recipe.language,
            recipe=composer.summary(recipe),
            name=f"Composed {recipe.language} stager",
        )
    except HeapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"saved: {path}")
    print(f"recipe: {composer.summary(recipe)}")
    return 0


def _plan(args, registry) -> int:
    from modules import planner
    from modules.errors import HeapError

    try:
        profile = _profile_from_args(args)
        entries = planner.plan(registry, profile)
    except HeapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                {
                    "profile": {
                        "os": profile.os,
                        "intent": profile.intent,
                        "secure_only": profile.secure_only,
                        "interpreters": sorted(profile.interpreters),
                        "utilities": sorted(profile.utilities),
                        "egress": sorted(profile.egress),
                        "lhost": profile.lhost,
                        "lport": profile.lport,
                    },
                    "plan": [
                        {
                            "score": entry.score,
                            "slug": entry.spec.slug,
                            "name": entry.spec.name,
                            "transport": entry.spec.transport,
                            "language": entry.spec.language,
                            "reasons": list(entry.reasons),
                        }
                        for entry in entries
                    ],
                },
                indent=2,
            )
        )
    elif args.plan or not args.auto:
        print(f"target: {profile.describe()}")
        print(f"{'SCORE':>5}  {'PAYLOAD':30} {'TRANSPORT':9} {'LANG':11} WHY")
        print("-" * 104)
        for entry in entries:
            print(planner.format_entry(entry))
        if not entries:
            print("no techniques match - widen the profile or enable --lab")
        print(f"\n{len(entries)} technique(s)")

    if not args.auto:
        return 0 if entries else 1
    if not entries:
        print("error: no technique matches the profile", file=sys.stderr)
        return 2

    best = entries[0]
    values = best.spec.defaults()
    values.update(planner.auto_fill(best.spec, profile))
    values.update(_parse_sets(args.sets))
    print(f"auto: {best.spec.slug} (score {best.score})", file=sys.stderr)
    return _build_payload(best.spec, values, args, registry)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="heaphasteus",
        description="Payload workbench with a TUI, adaptive-ready registry, "
        "encoders, wrappers, and a build manifest.",
    )
    parser.add_argument("--list", action="store_true", help="list payloads")
    parser.add_argument("--search", metavar="TEXT", help="search payloads")
    parser.add_argument("--generate", metavar="SLUG", help="build a payload")
    parser.add_argument(
        "--plan",
        action="store_true",
        help="rank payloads for a target profile",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="build the top-ranked payload for a target profile",
    )
    parser.add_argument(
        "--recipe",
        metavar="JSON|@FILE",
        help=(
            "render a capability recipe from JSON (execution, encryption, "
            "transport, packaging)"
        ),
    )
    parser.add_argument(
        "--os",
        dest="target_os",
        default="linux",
        choices=("linux", "macos", "windows"),
        help="target OS for --plan/--auto (default: linux)",
    )
    parser.add_argument(
        "--intent",
        default="revshell",
        choices=(
            "revshell",
            "bindshell",
            "exec",
            "download",
            "persistence",
            "any",
        ),
        help="target intent for --plan/--auto (default: revshell)",
    )
    parser.add_argument(
        "--interpreters",
        default="bash,python3",
        help="comma-separated target interpreters (default: bash,python3)",
    )
    parser.add_argument(
        "--utilities",
        default="curl,wget,nc,openssl,crontab,systemd",
        help="comma-separated target utilities",
    )
    parser.add_argument(
        "--egress",
        default="https,tls",
        help="comma-separated allowed egress (default: https,tls)",
    )
    parser.add_argument(
        "--lab",
        action="store_true",
        help="allow tcp/http transports (lab only; default is secure-only)",
    )
    parser.add_argument(
        "--lhost",
        default="127.0.0.1",
        help="target-facing host used by the planner (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--lport",
        type=int,
        default=4444,
        help="target-facing port used by the planner (default: 4444)",
    )
    parser.add_argument(
        "--set",
        dest="sets",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="set a payload option (repeatable)",
    )
    parser.add_argument(
        "--encoding",
        default="none",
        help="raw output encoding (none, base64, hex, url, gzip+base64)",
    )
    parser.add_argument(
        "--wrapper",
        default="none",
        help="executable wrapper (none, b64-exec, py-zlib, ps-encoded)",
    )
    parser.add_argument("--json", action="store_true", help="JSON list output")
    parser.add_argument(
        "--no-save", action="store_true", help="print instead of saving"
    )
    parser.add_argument("--tui", action="store_true", help="force the TUI")
    parser.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="launch the interactive capability composer",
    )
    parser.add_argument(
        "--plugins",
        action="store_true",
        help="list loaded plugins and exit",
    )
    args = parser.parse_args(argv)
    if (args.plan or args.auto) and args.generate:
        parser.error("--plan/--auto and --generate are mutually exclusive")
    if args.recipe and (args.plan or args.auto or args.generate):
        parser.error(
            "--recipe cannot be combined with --plan/--auto/--generate"
        )

    from modules import plugins
    from modules.errors import HeapError

    try:
        registry, loaded = plugins.bootstrap()
    except HeapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.plugins:
        if not loaded.plugins:
            print("no plugins loaded")
            return 0
        for api in loaded.plugins:
            print(
                f"{api.name}: {api.path} "
                f"(payloads={len(api.payload_specs)}, "
                f"packs={len(api.language_packs)}, "
                f"commands={len(api.commands)})"
            )
        for error in loaded.errors:
            print(f"error: {error}", file=sys.stderr)
        return 0

    if args.recipe:
        return _recipe(args)

    if args.plan or args.auto:
        return _plan(args, registry)

    if args.list or args.search:
        return _list_payloads(registry, args.search or "", args.json)

    if args.generate:
        return _generate(args, registry)

    if args.interactive:
        from modules.interactive import InteractiveSession

        try:
            InteractiveSession(registry, loaded).run()
        except HeapError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0

    try:
        from modules.tui import HeapApp
    except ImportError as exc:
        print(
            "error: TUI dependencies are missing. "
            "Install with: python3 -m pip install textual rich\n"
            f"({exc})",
            file=sys.stderr,
        )
        return 1

    try:
        HeapApp(registry=registry, loaded=loaded).run()
    except HeapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
