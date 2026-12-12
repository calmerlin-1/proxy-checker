"""Adaptive technique planner ("smart queue").

Given a target profile, rank payload specs by fit, reliability, stealth, and
transport policy.  The planner never hides its reasoning: every entry carries
the reasons it scored the way it did.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import HeapError
from .loader import Registry
from .specs import PayloadSpec

OS_ALIASES = {
    "linux": "linux",
    "mac": "macos",
    "macos": "macos",
    "darwin": "macos",
    "windows": "windows",
    "win": "windows",
}

SECURE_TRANSPORTS = {"tls", "https", "ssh", "local", "none"}
NETWORK_TRANSPORTS = {"tcp", "tls", "https", "ssh", "http"}
INTENTS = ("revshell", "bindshell", "exec", "download", "persistence", "any")


@dataclass(frozen=True)
class TargetProfile:
    os: str = "linux"
    arch: str = "any"
    interpreters: frozenset[str] = field(
        default_factory=lambda: frozenset({"bash", "python3"})
    )
    utilities: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {"curl", "wget", "nc", "openssl", "crontab", "systemd"}
        )
    )
    egress: frozenset[str] = field(
        default_factory=lambda: frozenset({"https", "tls"})
    )
    secure_only: bool = True
    intent: str = "revshell"
    lhost: str = "127.0.0.1"
    lport: int = 4444
    privilege: str = "user"

    def __post_init__(self) -> None:
        object.__setattr__(self, "os", normalize_os(self.os))
        object.__setattr__(self, "intent", self.intent.lower())
        object.__setattr__(
            self, "interpreters", frozenset(x.lower() for x in self.interpreters)
        )
        object.__setattr__(
            self, "utilities", frozenset(x.lower() for x in self.utilities)
        )
        object.__setattr__(self, "egress", frozenset(x.lower() for x in self.egress))
        if self.os not in {"linux", "macos", "windows"}:
            raise HeapError(f"unsupported target OS: {self.os!r}")
        if self.intent not in INTENTS:
            raise HeapError(f"intent must be one of: {', '.join(INTENTS)}")
        if not 1 <= self.lport <= 65535:
            raise HeapError("port must be between 1 and 65535")
        if not self.lhost.strip():
            raise HeapError("LHOST cannot be empty")

    @property
    def available(self) -> frozenset[str]:
        return self.interpreters | self.utilities | frozenset({self.os, "any"})

    def describe(self) -> str:
        mode = "secure-only" if self.secure_only else "lab (tcp/http allowed)"
        return (
            f"{self.os}/{self.arch} intent={self.intent} {mode} "
            f"interpreters={','.join(sorted(self.interpreters)) or '-'} "
            f"utilities={','.join(sorted(self.utilities)) or '-'} "
            f"egress={','.join(sorted(self.egress)) or '-'}"
        )


@dataclass(frozen=True)
class PlanEntry:
    spec: PayloadSpec
    score: int
    reasons: tuple[str, ...]


def normalize_os(value: str) -> str:
    key = value.strip().lower()
    return OS_ALIASES.get(key, key)


def _platform_matches(spec: PayloadSpec, profile: TargetProfile) -> bool:
    platforms = {p.lower() for p in spec.platforms}
    return not platforms or "any" in platforms or profile.os in platforms


def _requirements_met(spec: PayloadSpec, profile: TargetProfile) -> bool:
    available = profile.available
    return all(requirement.lower() in available for requirement in spec.requires)


def _language_available(spec: PayloadSpec, profile: TargetProfile) -> bool:
    language = spec.language.lower()
    if language in profile.interpreters:
        return True
    if language == "python":
        return any(item.startswith("python") for item in profile.interpreters)
    if language in {"bash", "sh"}:
        return bool({"bash", "sh"} & profile.interpreters)
    if language == "powershell":
        return bool({"powershell", "pwsh"} & profile.interpreters)
    if language == "c":
        return "gcc" in profile.utilities
    return language in profile.utilities


def _transport_allowed(spec: PayloadSpec, profile: TargetProfile) -> bool:
    transport = spec.transport.lower()
    if profile.secure_only and transport not in SECURE_TRANSPORTS:
        return False
    if transport == "https" and "https" not in profile.egress:
        return False
    if transport == "tls" and "tls" not in profile.egress:
        return False
    if transport == "ssh" and "ssh" not in profile.egress:
        return False
    if transport == "http" and "http" not in profile.egress:
        return False
    return True


def score(spec: PayloadSpec, profile: TargetProfile) -> PlanEntry:
    points = 40
    reasons: list[str] = []

    if profile.intent != "any" and spec.category == profile.intent:
        points += 25
        reasons.append(f"intent {spec.category}")
    elif profile.intent == "any":
        points += 5
        reasons.append("any intent")

    points += spec.reliability * 6
    points += spec.stealth * 3
    reasons.append(f"reliability {spec.reliability}/5")
    reasons.append(f"stealth {spec.stealth}/5")

    transport = spec.transport.lower()
    if transport in {"tls", "https", "ssh"}:
        points += 15
        reasons.append(f"transport {transport} (secure)")
    elif transport in {"local", "none"}:
        points += 5
        reasons.append(f"transport {transport}")
    else:
        reasons.append(f"transport {transport} (lab)")

    if _language_available(spec, profile):
        points += 10
        reasons.append(f"native {spec.language}")
    elif spec.language in profile.utilities:
        points += 5
        reasons.append(f"tool {spec.language}")

    if profile.os in spec.platforms:
        points += 5
        reasons.append(f"platform {profile.os}")
    elif not spec.platforms or "any" in spec.platforms:
        points += 2

    if spec.interactive and profile.intent in {"revshell", "bindshell"}:
        points += 5
        reasons.append("interactive")

    if spec.requires:
        reasons.append("requires " + ", ".join(spec.requires))
    else:
        points += 5
        reasons.append("no target dependencies")

    if spec.requires and set(r.lower() for r in spec.requires) <= profile.interpreters:
        points += 3
        reasons.append("pure interpreter")

    return PlanEntry(spec=spec, score=points, reasons=tuple(reasons))


def plan(
    registry: Registry,
    profile: TargetProfile,
    limit: int = 25,
) -> list[PlanEntry]:
    """Return ranked techniques that fit *profile*."""
    entries: list[PlanEntry] = []
    for spec in registry.all():
        if profile.intent != "any" and spec.category != profile.intent:
            continue
        if not _platform_matches(spec, profile):
            continue
        if not _requirements_met(spec, profile):
            continue
        if not _transport_allowed(spec, profile):
            continue
        entries.append(score(spec, profile))

    entries.sort(key=lambda entry: (-entry.score, entry.spec.name.lower()))
    return entries[:limit]


def auto_fill(spec: PayloadSpec, profile: TargetProfile) -> dict[str, str]:
    """Return option values the planner can infer from the profile."""
    values: dict[str, str] = {}
    names = set(spec.option_names)
    if "LHOST" in names:
        values["LHOST"] = profile.lhost
    if "LPORT" in names:
        values["LPORT"] = str(profile.lport)
    if "URL" in names and profile.lhost:
        extension = ".exe" if "windows" in spec.platforms else ".bin"
        values["URL"] = f"https://{profile.lhost}:8443/payload{extension}"
    if "VERIFY" in names:
        values["VERIFY"] = "true" if profile.secure_only else "false"
    if "S_CLIENT_OPTS" in names:
        values["S_CLIENT_OPTS"] = (
            "-verify_return_error" if profile.secure_only else ""
        )
    return values


def parse_csv(value: str) -> frozenset[str]:
    return frozenset(
        part.strip().lower() for part in value.split(",") if part.strip()
    )


def format_entry(entry: PlanEntry) -> str:
    return (
        f"{entry.score:3d}  {entry.spec.slug:28} "
        f"{entry.spec.transport:7} {entry.spec.language:11} "
        f"{'; '.join(entry.reasons[:3])}"
    )
