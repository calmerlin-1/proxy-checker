# Design notes

## Why data-driven specs?

A payload is metadata plus a template:

```json
{
  "slug": "revshell/python",
  "template": "revshell/python.txt",
  "options": [{"name": "LHOST", "kind": "host"}, {"name": "LPORT", "kind": "port"}]
}
```

The loader validates that every `{{PLACEHOLDER}}` has a declared option and every
declared option is used. That catches the most common template bug before a
payload is generated.

## Capability model

The interactive composer separates four stages:

1. **execution** — how code runs
2. **encryption** — how bytes are protected
3. **transport** — how bytes move
4. **packaging** — how bytes are bundled

A `LanguagePack` lists primitives for each stage. A `Recipe` selects one primitive
per stage. The Python renderer composes them into a target-side stager; the
generic renderer emits a scaffold with the selected snippets.

This is deliberately not a hardcoded technique list. Adding a language or a new
execution method is data + a renderer, not a new branch in the UI.

## Adaptive planner (implemented)

The planner takes a `TargetProfile` and ranks techniques:

```text
profile: linux, python3+bash, curl+openssl, egress https+tls, secure_only
intent:  revshell
  -> revshell/python-tls   136  (intent, reliability 4/5, tls, native python)
  -> revshell/bash-tls     133  (intent, reliability 4/5, tls, native bash)
  -> revshell/python       excluded (tcp, insecure)
```

Scoring is additive: intent match, reliability, stealth, secure transport,
native language availability, platform fit, interactivity, and dependency
simplicity. Every `PlanEntry` carries the reasons that produced its score.

Defaults are intelligent, not hidden: the Plan tab shows the score and reasons,
and the user can override every filter. `auto_fill()` derives LHOST, LPORT, and
URL values, and flips TLS verification off only when lab mode is explicitly on.

## Transport policy

`TargetProfile.secure_only` defaults to true. In that mode the planner excludes
`tcp` and `http` techniques. TLS, HTTPS, SSH, local, and none are allowed.
Egress is a separate allow-list (`https`, `tls` by default), so a TLS technique
is only ranked if the target is expected to reach it.

TLS payloads verify certificates by default:

- Python: `VERIFY=true`, optional `CA_FILE`
- Bash: `S_CLIENT_OPTS=-verify_return_error`
- PowerShell: `VERIFY=true`

Lab auto-fill sets `VERIFY=false` and clears `S_CLIENT_OPTS` for self-signed
listeners. Manual selection still exposes raw TCP payloads, with a visible
warning in the Configure tab and `info` output.

## Plugin trust

Plugins execute arbitrary Python at startup. There is no sandbox. Only load
plugins you trust. A future version should add a trust prompt and a signature
manifest.

## Safety boundary

The project is dual-use. It generates reverse shells, bind shells, downloaders,
and persistence. It does not include credential theft, browser data extraction,
or target discovery. Use it only on systems you own or are authorized to test.

Authorization is not implicit in a target profile. A profile describes what a
target can run; it is not permission to run anything on it. Keep the written
scope, engagement dates, and operator identity in the runbook, and prefer an
isolated lab network. See [AUTHORIZED.md](AUTHORIZED.md).
