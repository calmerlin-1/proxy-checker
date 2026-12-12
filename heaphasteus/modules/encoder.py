"""Raw output encodings.

Encoders transform the rendered payload into a transport representation
(Base64, hex, URL-escaped, gzip+Base64).  They do **not** produce an
executable wrapper -- use :mod:`modules.obfuscator` for that.
"""

from __future__ import annotations

import base64
import gzip
import urllib.parse

from .errors import BuildError

ENCODERS: dict[str, str] = {
    "none": "Raw payload",
    "base64": "Base64 text",
    "hex": "Hex dump",
    "url": "URL-encoded",
    "gzip+base64": "Gzip then Base64",
}


def encode(text: str, name: str = "none") -> str:
    """Encode *text* using the named encoder."""
    if name not in ENCODERS:
        raise BuildError(
            f"unknown encoder {name!r} (choose from {', '.join(ENCODERS)})"
        )

    data = text.encode("utf-8")

    if name == "none":
        return text
    if name == "base64":
        return base64.b64encode(data).decode("ascii")
    if name == "hex":
        return data.hex()
    if name == "url":
        return urllib.parse.quote(text, safe="")
    if name == "gzip+base64":
        packed = gzip.compress(data, mtime=0)
        return base64.b64encode(packed).decode("ascii")

    raise BuildError(f"unhandled encoder {name!r}")  # pragma: no cover
