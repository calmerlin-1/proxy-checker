"""Payload and manifest persistence."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .builder import BuildResult
from .errors import OutputError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PAYLOADS_DIR = PROJECT_ROOT / "payloads"
OUTPUT_DIR = PROJECT_ROOT / "output"
MANIFEST = OUTPUT_DIR / "manifest.json"

_SCRIPT_EXTENSIONS = {"sh", "py", "php", "ps1"}


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for index in range(2, 10_000):
        candidate = path.with_name(f"{stem}_{index}{suffix}")
        if not candidate.exists():
            return candidate
    raise OutputError(f"cannot find a free filename for {path.name}")


def _read_manifest(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        backup = path.with_name(f"{path.name}.corrupt-{_timestamp()}")
        try:
            path.replace(backup)
        except OSError:
            pass
        return []
    if not isinstance(data, list):
        return []
    return [entry for entry in data if isinstance(entry, dict)]


def _write_manifest(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(
            json.dumps(entries, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError as exc:
        raise OutputError(f"cannot write manifest: {exc}") from exc


def save(result: BuildResult, root: Path | None = None) -> Path:
    """Write *result* to ``payloads/`` and append it to the manifest."""
    root = root or PROJECT_ROOT
    payload_dir = root / "payloads"
    output_dir = root / "output"
    manifest = output_dir / "manifest.json"

    try:
        payload_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise OutputError(f"cannot create output directories: {exc}") from exc

    path = _unique_path(payload_dir / result.filename)
    try:
        path.write_text(result.text, encoding="utf-8")
        mode = 0o700 if path.suffix.lstrip(".") in _SCRIPT_EXTENSIONS else 0o600
        path.chmod(mode)
    except OSError as exc:
        raise OutputError(f"cannot write payload: {exc}") from exc

    entries = _read_manifest(manifest)
    entries.append(result.manifest_record(path, root))
    _write_manifest(manifest, entries)
    return path


_COMPOSE_EXTENSIONS = {
    "python": "py",
    "bash": "sh",
    "sh": "sh",
    "powershell": "ps1",
    "php": "php",
    "c": "c",
    "text": "txt",
}


def save_generated(
    text: str,
    *,
    language: str,
    recipe: str = "",
    name: str = "Composed payload",
    root: Path | None = None,
) -> Path:
    """Save composer output and add it to the manifest."""
    root = root or PROJECT_ROOT
    payload_dir = root / "payloads"
    output_dir = root / "output"
    manifest = output_dir / "manifest.json"

    try:
        payload_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise OutputError(f"cannot create output directories: {exc}") from exc

    extension = _COMPOSE_EXTENSIONS.get(language, "txt")
    created = _timestamp()
    filename = f"{created}_compose_{language}.{extension}"
    path = _unique_path(payload_dir / filename)
    try:
        path.write_text(text, encoding="utf-8")
        path.chmod(0o700)
    except OSError as exc:
        raise OutputError(f"cannot write composed payload: {exc}") from exc

    try:
        relative = str(path.relative_to(root))
    except ValueError:
        relative = str(path)

    record = {
        "created": created,
        "slug": f"compose/{language}",
        "name": name,
        "file": relative,
        "size": len(text.encode("utf-8")),
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "encoding": "recipe",
        "wrapper": "none",
        "options": {"recipe": recipe} if recipe else {},
    }
    entries = _read_manifest(manifest)
    entries.append(record)
    _write_manifest(manifest, entries)
    return path


def load_history(root: Path | None = None, limit: int | None = None) -> list[dict]:
    """Return manifest records, newest first."""
    root = root or PROJECT_ROOT
    entries = _read_manifest(root / "output" / "manifest.json")
    entries.reverse()
    if limit is not None:
        entries = entries[:limit]
    return entries


def manifest_path(root: Path | None = None) -> Path:
    return (root or PROJECT_ROOT) / "output" / "manifest.json"


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"
