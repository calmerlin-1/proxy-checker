"""Per-language capability catalog.

A capability pack describes the primitives a language can use, grouped into
four stages:

    execution  - how code runs
    encryption - how bytes are protected
    transport  - how bytes move
    packaging  - how bytes are bundled

The catalog is data, not policy: the composer and planner decide what to do
with it.  Plugins can register additional packs at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass, field

CATEGORIES = ("execution", "encryption", "transport", "packaging")


@dataclass(frozen=True)
class Primitive:
    """One capability primitive in a language pack."""

    key: str
    name: str
    category: str
    description: str
    snippet: str
    requires: tuple[str, ...] = ()
    security: str = "standard"
    notes: str = ""

    def __post_init__(self) -> None:
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown capability category: {self.category!r}")


@dataclass(frozen=True)
class LanguagePack:
    """A collection of primitives for one language."""

    language: str
    name: str
    version: str
    primitives: tuple[Primitive, ...]
    renderer: str = "generic"
    notes: str = ""

    def by_category(self, category: str | None = None) -> list[Primitive]:
        if category is None:
            return list(self.primitives)
        return [p for p in self.primitives if p.category == category]

    def get(self, key: str) -> Primitive:
        for primitive in self.primitives:
            if primitive.key == key:
                return primitive
        raise KeyError(key)

    def categories(self) -> dict[str, list[Primitive]]:
        grouped: dict[str, list[Primitive]] = {c: [] for c in CATEGORIES}
        for primitive in self.primitives:
            grouped[primitive.category].append(primitive)
        return grouped


# ---------------------------------------------------------------------------
# Python pack
# ---------------------------------------------------------------------------

_PYTHON_PRIMITIVES = (
    # -- execution ----------------------------------------------------------
    Primitive(
        key="subprocess",
        name="subprocess",
        category="execution",
        description="Child processes with pipes, I/O, and exit handling.",
        requires=("python3",),
        snippet=(
            "import subprocess\n"
            'subprocess.run(["/bin/sh", "-c", "id"], check=False)'
        ),
    ),
    Primitive(
        key="os-exec",
        name="os.exec* / posix_spawn",
        category="execution",
        description="Replace the current process or spawn one without a shell.",
        requires=("python3",),
        snippet=(
            "import os\n"
            'os.execv("/bin/sh", ["/bin/sh", "-c", "id"])'
        ),
    ),
    Primitive(
        key="memfd",
        name="memfd_create + mmap + ctypes",
        category="execution",
        description="Stage bytes in RAM and execute them (Linux; SELinux-dependent).",
        requires=("python3", "linux"),
        security="experimental",
        notes="Requires Linux and a policy that allows executing memfd files.",
        snippet=(
            "import os\n"
            'fd = os.memfd_create("payload")\n'
            "os.write(fd, PAYLOAD)\n"
            "os.fchmod(fd, 0o700)\n"
            "# execute /proc/self/fd/<fd> or load via ctypes"
        ),
    ),
    Primitive(
        key="inmem",
        name="exec / compile / runpy",
        category="execution",
        description="Run Python code in memory without touching disk.",
        requires=("python3",),
        snippet=(
            "code = PAYLOAD.decode()\n"
            'exec(compile(code, "<payload>", "exec"), {"__name__": "__main__"})'
        ),
    ),
    # -- encryption ---------------------------------------------------------
    Primitive(
        key="hashlib",
        name="hashlib",
        category="encryption",
        description="SHA-2, SHA-3, BLAKE2, PBKDF2, and scrypt.",
        requires=("python3",),
        security="strong",
        snippet=(
            "import hashlib\n"
            "digest = hashlib.sha256(PAYLOAD).hexdigest()"
        ),
    ),
    Primitive(
        key="hmac",
        name="hmac",
        category="encryption",
        description="Message authentication over a shared key.",
        requires=("python3",),
        security="strong",
        snippet=(
            "import hashlib, hmac\n"
            "tag = hmac.new(KEY, PAYLOAD, hashlib.sha256).digest()"
        ),
    ),
    Primitive(
        key="secrets",
        name="secrets",
        category="encryption",
        description="CSPRNG bytes and tokens for keys and nonces.",
        requires=("python3",),
        security="strong",
        snippet=(
            "import secrets\n"
            "KEY = secrets.token_bytes(32)\n"
            "NONCE = secrets.token_bytes(16)"
        ),
    ),
    Primitive(
        key="ssl",
        name="ssl",
        category="encryption",
        description="TLS sockets with certificate and hostname checks.",
        requires=("python3",),
        security="strong",
        snippet=(
            "import ssl\n"
            "ctx = ssl.create_default_context()"
        ),
    ),
    Primitive(
        key="stream-hmac",
        name="HMAC-SHA256 stream + tag",
        category="encryption",
        description="Counter-mode keystream with an HMAC tag (stdlib-only AEAD-style construction).",
        requires=("python3",),
        security="custom",
        notes=(
            "Python has no native AES-GCM/ChaCha20. This is a stream/HMAC "
            "construction, not a substitute for a reviewed AEAD library."
        ),
        snippet=(
            "import hashlib, hmac\n"
            "\n"
            "def stream_xor(data, key, nonce=b\"\"):\n"
            "    out = bytearray()\n"
            "    counter = 0\n"
            "    while len(out) < len(data):\n"
            "        block = hmac.new(key, nonce + counter.to_bytes(8, \"big\"), hashlib.sha256).digest()\n"
            "        chunk = data[len(out):len(out) + 32]\n"
            "        out.extend(a ^ b for a, b in zip(chunk, block))\n"
            "        counter += 1\n"
            "    return bytes(out)"
        ),
    ),
    # -- transport ----------------------------------------------------------
    Primitive(
        key="socket",
        name="socket",
        category="transport",
        description="TCP, UDP, and Unix domain sockets.",
        requires=("python3",),
        snippet=(
            "import socket\n"
            's = socket.create_connection(("127.0.0.1", 4444))'
        ),
    ),
    Primitive(
        key="ssl-socket",
        name="ssl over socket",
        category="transport",
        description="TLS-wrapped TCP with certificate validation.",
        requires=("python3",),
        security="strong",
        snippet=(
            "import socket, ssl\n"
            "ctx = ssl.create_default_context()\n"
            's = ctx.wrap_socket(socket.create_connection(("127.0.0.1", 4444)), server_hostname="127.0.0.1")'
        ),
    ),
    Primitive(
        key="http",
        name="http.client / urllib",
        category="transport",
        description="HTTP/1.1 requests and responses.",
        requires=("python3",),
        snippet=(
            "import urllib.request\n"
            'with urllib.request.urlopen("https://127.0.0.1:8443/payload") as r:\n'
            "    data = r.read()"
        ),
    ),
    Primitive(
        key="asyncio",
        name="asyncio",
        category="transport",
        description="Async sockets, streams, and subprocesses.",
        requires=("python3",),
        snippet=(
            "import asyncio\n"
            "\n"
            "async def recv():\n"
            '    reader, writer = await asyncio.open_connection("127.0.0.1", 4444, ssl=True)\n'
            "    data = await reader.read()\n"
            "    writer.close()\n"
            "\n"
            "asyncio.run(recv())"
        ),
    ),
    Primitive(
        key="smtp",
        name="smtplib / poplib / imaplib / ftplib",
        category="transport",
        description="Standard mail and file-transfer protocols.",
        requires=("python3",),
        snippet=(
            "import smtplib\n"
            'with smtplib.SMTP_SSL("smtp.example.com", 465) as s:\n'
            '    s.login("user", "pass")'
        ),
    ),
    # -- packaging ----------------------------------------------------------
    Primitive(
        key="zip",
        name="zipfile / zipapp",
        category="packaging",
        description="ZIP archives and executable .pyz bundles.",
        requires=("python3",),
        snippet=(
            "import io, zipfile\n"
            "buf = io.BytesIO()\n"
            'with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:\n'
            '    z.writestr("payload", PAYLOAD)\n'
            "blob = buf.getvalue()"
        ),
    ),
    Primitive(
        key="tar",
        name="tarfile",
        category="packaging",
        description="Tar and compressed tarballs.",
        requires=("python3",),
        snippet=(
            "import io, tarfile\n"
            "buf = io.BytesIO()\n"
            'with tarfile.open(fileobj=buf, mode="w:gz") as t:\n'
            '    info = tarfile.TarInfo("payload")\n'
            "    info.size = len(PAYLOAD)\n"
            "    t.addfile(info, io.BytesIO(PAYLOAD))\n"
            "blob = buf.getvalue()"
        ),
    ),
    Primitive(
        key="compress",
        name="zlib / gzip / bz2 / lzma",
        category="packaging",
        description="Compression codecs from the standard library.",
        requires=("python3",),
        snippet=(
            "import zlib\n"
            "blob = zlib.compress(PAYLOAD, 9)"
        ),
    ),
    Primitive(
        key="zipimport",
        name="zipimport",
        category="packaging",
        description="Import Python modules directly from a ZIP archive.",
        requires=("python3",),
        notes="Needs a real archive path or an in-memory zipimporter shim.",
        snippet=(
            "import zipimport\n"
            "importer = zipimport.zipimporter(\"bundle.pyz\")"
        ),
    ),
    Primitive(
        key="serialize",
        name="json / base64 / struct / marshal",
        category="packaging",
        description="Encoding, framing, and serialization helpers.",
        requires=("python3",),
        snippet=(
            "import base64, json, struct\n"
            "blob = base64.b64encode(PAYLOAD)\n"
            'header = struct.pack("!I", len(PAYLOAD))\n'
            'doc = json.dumps({"size": len(PAYLOAD)})'
        ),
    ),
)

PYTHON_PACK = LanguagePack(
    language="python",
    name="Python 3 standard library",
    version="3.8+",
    renderer="python",
    notes=(
        "Stdlib-only. No native AES-GCM/ChaCha20; use ssl for transport "
        "or the stream-hmac primitive for at-rest protection."
    ),
    primitives=_PYTHON_PRIMITIVES,
)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_PACKS: dict[str, LanguagePack] = {PYTHON_PACK.language: PYTHON_PACK}


def register_pack(pack: LanguagePack, *, replace: bool = False) -> None:
    """Register a language pack (used by plugins)."""
    if pack.language in _PACKS and not replace:
        raise ValueError(f"language pack already registered: {pack.language}")
    _PACKS[pack.language] = pack


def get_pack(language: str) -> LanguagePack:
    try:
        return _PACKS[language]
    except KeyError as exc:
        raise KeyError(f"unknown language pack: {language}") from exc


def list_packs() -> list[LanguagePack]:
    return sorted(_PACKS.values(), key=lambda p: p.language)


def pack_languages() -> list[str]:
    return sorted(_PACKS)
