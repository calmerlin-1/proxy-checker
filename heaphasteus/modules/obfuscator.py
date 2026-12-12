"""Executable wrappers ("obfuscators").

A wrapper takes a rendered script and produces a new one-liner that decodes and
runs it.  This is useful for transport and for keeping long payloads compact;
it is not a substitute for a proper crypter and makes no AV-evasion claims.

Only pick a wrapper whose language matches the payload.  ``b64-exec`` knows how
to build a launcher for bash/sh, Python, PHP, and PowerShell.
"""

from __future__ import annotations

import base64
import zlib

from .errors import BuildError

WRAPPERS: dict[str, str] = {
    "none": "No wrapper",
    "b64-exec": "Base64 decode + execute (language-aware)",
    "py-zlib": "Python zlib packer",
    "ps-encoded": "PowerShell -EncodedCommand",
}

_SUPPORTED: dict[str, set[str]] = {
    "none": {"bash", "sh", "python", "php", "powershell", "c", "text"},
    "b64-exec": {"bash", "sh", "python", "php", "powershell"},
    "py-zlib": {"python"},
    "ps-encoded": {"powershell"},
}


def supported_wrappers(language: str) -> list[str]:
    """Return wrapper names that can be applied to *language*."""
    return [name for name in WRAPPERS if language in _SUPPORTED.get(name, set())]


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _utf16le_b64(text: str) -> str:
    return _b64(text.encode("utf-16-le"))


def _powershell_encoded(text: str) -> str:
    return (
        "powershell -NoP -NonI -W Hidden -EncodedCommand " + _utf16le_b64(text)
    )


def wrap(text: str, name: str = "none", language: str = "bash") -> str:
    """Wrap *text* in an executable launcher."""
    if name not in WRAPPERS:
        raise BuildError(
            f"unknown wrapper {name!r} (choose from {', '.join(WRAPPERS)})"
        )
    if language not in _SUPPORTED.get(name, set()):
        supported = ", ".join(supported_wrappers(language)) or "none"
        raise BuildError(
            f"wrapper {name!r} does not support {language} "
            f"(available: {supported})"
        )

    if name == "none":
        return text

    if name == "b64-exec":
        blob = _b64(text.encode("utf-8"))
        if language in {"bash", "sh"}:
            return f'bash -c "$(printf %s \'{blob}\' | base64 -d)"'
        if language == "python":
            return f'python3 -c "import base64;exec(base64.b64decode(\'{blob}\'))"'
        if language == "php":
            return f'php -r "eval(base64_decode(\'{blob}\'));"'
        if language == "powershell":
            return _powershell_encoded(text)

    if name == "py-zlib":
        blob = _b64(zlib.compress(text.encode("utf-8"), 9))
        return (
            'python3 -c "import base64,zlib;'
            f"exec(zlib.decompress(base64.b64decode('{blob}')))"
            '"'
        )

    if name == "ps-encoded":
        return _powershell_encoded(text)

    raise BuildError(f"unhandled wrapper {name!r}")  # pragma: no cover
