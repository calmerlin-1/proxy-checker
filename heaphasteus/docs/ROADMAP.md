# Roadmap

The goal is a payload workbench that beats a static generator on **control** and
**context awareness**, not on a giant module count.

> **Authorized use only.** Every technique in this roadmap is for systems you
> own or have explicit written permission to test. See [AUTHORIZED.md](AUTHORIZED.md).
> The project does not add credential theft, target discovery, or unattended
> exploitation helpers.

## Phase 1 — solid core (done)

- [x] Data-driven payload registry (`specs.json` + templates)
- [x] Strict option validation and template placeholder checks
- [x] Encoders and executable wrappers
- [x] Build manifest and history
- [x] Textual TUI: browser, options, preview, console, history
- [x] CLI: list/search/generate
- [x] Plugin system with inline templates, language packs, commands
- [x] Interactive capability composer (Python pack)
- [x] Python primitive catalog: execution, encryption, transport, packaging

## Phase 2 — adaptive planner / smart queue (done)

- [x] Extend `specs.json` with `requires`, `transport`, `reliability`, `stealth`,
      `interactive`
- [x] `modules/planner.py`:
  - `TargetProfile` (OS, arch, interpreters, utilities, egress, privilege)
  - filter by platform, requirements, transport policy
  - score by intent match, reliability, stealth, secure transport, simplicity
  - `PlanEntry` with reasons; `auto_fill()` for LHOST/LPORT/URL/TLS verification
- [x] TUI **Plan** tab: target profile form, ranked table, "Load best"
- [x] Console commands: `plan`, `profile`, `auto`
- [x] CLI: `--plan`, `--auto`, `--os`, `--intent`, `--interpreters`,
      `--utilities`, `--egress`, `--lab`, `--lhost`, `--lport`

## Phase 3 — secure transports by default (mostly done)

- [x] Transport policy: `secure_only` rejects `tcp`/`http` unless lab mode is on
- [x] TLS reverse shells:
  - [x] `revshell/python-tls` (verified by default, `VERIFY`/`CA_FILE`)
  - [x] `revshell/bash-tls` (openssl s_client, `S_CLIENT_OPTS`)
  - [x] `revshell/powershell-tls` (SslStream, `VERIFY`)
- [x] HTTPS defaults for download payloads; `curl --proto '=https'` and
      `wget --https-only` secure defaults
- [ ] SSH transport option (remote forwarding / scp staging)
- [x] Clear warnings when a lab-only transport is selected
- [x] Planner auto-fill switches TLS verification off only in lab mode

## Phase 4 — packaging and encryption stages (partial)

- [x] Language-level packaging/encryption primitives in `capabilities.py`
- [x] Composer emits packaging/encryption stages for Python
- [x] TUI **Compose** selectors for packaging/encryption
- [ ] `modules/package.py`: raw, zip, tar.gz, gzip, base64, pyz
- [ ] `modules/crypto.py`: stdlib stream-HMAC, OpenSSL CLI, age/gpg adapters
- [ ] Builder pipeline: render -> package -> encrypt -> output
- [ ] Manifest records package/encryption metadata

## Phase 5 — more languages and execution methods

- [x] TUI **Compose** tab (same recipe model as `-i`)
- [ ] Ruby pack
- [ ] Perl pack
- [ ] Node.js pack
- [ ] Go pack
- [ ] Rust pack
- [ ] Java pack
- [ ] Per-language execution methods:
  - [ ] Ruby: `system`, `exec`, `IO.popen`, `eval`
  - [ ] Perl: `system`, `exec`, backticks, `eval`
  - [ ] Node: `child_process`, `vm`, `eval`
  - [ ] Go: `os/exec`, `syscall.Exec`
  - [ ] Rust: `std::process::Command`
  - [ ] Java: `ProcessBuilder`, `Runtime.exec`

## Phase 6 — quality and packaging

- [x] Stdlib `unittest` suite for specs, renderer, builder, composer, planner
- [x] Headless TUI smoke tests (`run_test`)
- [ ] ruff + mypy clean
- [ ] shell completion
- [ ] signed plugin manifest / trust prompt
- [ ] optional `pipx` packaging

## Non-goals

- No stealth/AV-evasion claims. Encoders are transport representations, not a
  crypter.
- No credential harvesting, browser data theft, or targeting helpers.
- No automatic exploitation of third-party systems.
