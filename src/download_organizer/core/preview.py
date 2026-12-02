"""Read-only discovery and classification of files in a selected folder."""

from __future__ import annotations

import hashlib
import math
import os
import stat
import time
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event
from typing import Literal

from .database import Repository
from .settings import Settings
from .taxonomy import name_key, validate_name

_TYPE_GROUPS = (
    ("Media", "Images", "avif bmp gif heic jpeg jpg png svg tif tiff webp"),
    ("Media", "Video", "avi m4v mkv mov mp4 mpeg webm"),
    ("Media", "Audio", "aac flac m4a mp3 ogg opus wav"),
    ("Software", "Installers", "appimage deb dmg exe msi msix pkg rpm"),
    ("Software", "Archives", "7z bz2 gz rar tar tgz xz zip"),
    ("Software", "Scripts", "bat cmd ps1 py sh"),
    ("Engineering", "CAD", "dwg dxf fcstd iges igs step stp"),
    ("Engineering", "3D_Printing", "3mf gcode obj stl"),
)
_RULES = {
    f".{suffix}": (category, child)
    for category, child, extensions in _TYPE_GROUPS
    for suffix in extensions.split()
}
_TRANSIENT_SUFFIXES = {
    ".crdownload", ".download", ".filepart", ".opdownload", ".part", ".partial", ".tmp"
}
_READ_SIZE = 1024 * 1024
_HIDDEN = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0)
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)


@dataclass(frozen=True, slots=True)
class PreviewItem:
    source: Path
    status: Literal["ready", "review", "waiting"]
    reason: str
    destination: Path | None = None
    sha256: str | None = None


class ScanCancelled(Exception):
    """The caller canceled a scan before its results were complete."""


def _check_cancel(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise ScanCancelled


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & _REPARSE_POINT
    )


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _file_matches(info: os.stat_result, initial: os.stat_result) -> bool:
    return stat.S_ISREG(info.st_mode) and not _is_link(info) and (
        _identity(info) == _identity(initial)
    )


def _stable_hash(path: Path, initial: os.stat_result, cancel: Event | None) -> str | None:
    if not _file_matches(path.lstat(), initial):
        return None
    flags = (
        os.O_RDONLY | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    )
    with os.fdopen(os.open(path, flags), "rb") as file:
        if not _file_matches(os.fstat(file.fileno()), initial):
            return None
        digest = hashlib.sha256()
        remaining = initial.st_size
        while remaining:
            _check_cancel(cancel)
            chunk = file.read(min(remaining, _READ_SIZE))
            if not chunk:
                return None
            digest.update(chunk)
            remaining -= len(chunk)
        if not (
            _file_matches(os.fstat(file.fileno()), initial)
            and _file_matches(path.lstat(), initial)
        ):
            return None
    return digest.hexdigest()


def _select_root(path: Path) -> Path:
    expanded = path.expanduser()
    # Check each prefix so a selected root cannot be redirected through a link.
    for prefix in (*reversed(expanded.parents), expanded):
        info = prefix.lstat()
        if _is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Select a folder without symbolic links: {path}")
    return expanded.resolve(strict=True)


def save_preview_correction(
    repository: Repository,
    source_directory: Path,
    item: PreviewItem,
    category: str,
    subcategory: str | None,
) -> None:
    """Remember a user's choice after confirming the file still matches the preview."""
    if item.sha256 is None:
        raise ValueError("Scan the file successfully before saving a correction.")
    source = _select_root(source_directory)
    if item.source.parent != source:
        raise ValueError("The file is outside the selected source folder. Scan again.")
    try:
        initial = item.source.lstat()
        digest = _stable_hash(item.source, initial, None)
    except OSError as error:
        raise ValueError("The file could not be verified. Scan again.") from error
    if digest is None or digest != item.sha256:
        raise ValueError("The file changed since the preview. Scan again.")
    repository.save_correction(digest, category, subcategory)


def _approved_components(
    taxonomy: dict[str, list[str]], assignment: tuple[str, str | None]
) -> tuple[str, ...] | None:
    category, child = assignment
    if category not in taxonomy or (child is not None and child not in taxonomy[category]):
        return None
    components = (category,) if child is None else (category, child)
    try:
        return tuple(validate_name(component) for component in components)
    except ValueError:
        return None


def _check_destination(root: Path, relative: tuple[str, ...]) -> str | None:
    # Inspect only existing ancestors. A missing directory cannot contain a collision.
    current = root
    for component in relative[:-1]:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            return None
        if _is_link(info) or not stat.S_ISDIR(info.st_mode):
            return "A destination folder is blocked by a file or link"
    try:
        (current / relative[-1]).lstat()
    except FileNotFoundError:
        return None
    return "The proposed destination already exists"


def scan_preview(
    settings: Settings,
    repository: Repository,
    *,
    settle_seconds: float = 1.0,
    cancel: Event | None = None,
) -> list[PreviewItem]:
    """Scan immediate children and show proposed destinations without writing files."""
    if not math.isfinite(settle_seconds) or settle_seconds < 0:
        raise ValueError("Settling interval must be finite and non-negative")
    _check_cancel(cancel)
    source = _select_root(settings.source_directory)
    destination = _select_root(settings.destination_directory)
    if source.is_relative_to(destination):
        raise ValueError("The destination folder must differ from and not contain the source")

    taxonomy = repository.approved_taxonomy()
    items: dict[str, PreviewItem] = {}
    candidates: list[tuple[Path, os.stat_result]] = []
    for path in source.iterdir():
        _check_cancel(cancel)
        if path.name.startswith(".") or path.suffix.casefold() in _TRANSIENT_SUFFIXES:
            continue
        try:
            initial = path.lstat()
        except OSError:
            items[path.name] = PreviewItem(path, "review", "File could not be inspected")
            continue
        if getattr(initial, "st_file_attributes", 0) & _HIDDEN:
            continue
        if not _is_link(initial) and stat.S_ISREG(initial.st_mode):
            candidates.append((path, initial))

    if candidates:
        if cancel is None:
            time.sleep(settle_seconds)
        elif cancel.wait(settle_seconds):
            raise ScanCancelled
    proposed: dict[tuple[str, ...], Path] = {}
    candidates.sort(key=lambda item: (name_key(item[0].name), item[0].name))
    for path, initial in candidates:
        _check_cancel(cancel)
        filename = path.name
        try:
            validate_name(filename, max_bytes=255)
        except ValueError:
            items[filename] = PreviewItem(path, "review", "Filename is not portable")
            continue
        try:
            digest = _stable_hash(path, initial, cancel)
        except FileNotFoundError:
            digest = None
        except OSError:
            items[filename] = PreviewItem(path, "review", "File could not be read")
            continue
        if digest is None:
            items[filename] = PreviewItem(path, "waiting", "File changed during the scan")
            continue

        correction = repository.find_correction(digest)
        assignment = _RULES.get(path.suffix.casefold())
        reason = "Matched a filename extension"
        if correction:
            assignment = (correction["category"], correction["subcategory"])
            reason = "Matched a saved correction"
        if assignment is None:
            items[filename] = PreviewItem(
                path, "review", "No deterministic file type matched", sha256=digest
            )
            continue
        components = _approved_components(taxonomy, assignment)
        if components is None:
            items[filename] = PreviewItem(
                path, "review", "The matched category needs approval", sha256=digest
            )
            continue

        relative = (*components, filename)
        target = destination.joinpath(*relative)
        try:
            conflict = _check_destination(destination, relative)
        except OSError:
            conflict = "Destination could not be inspected"
        if conflict:
            items[filename] = PreviewItem(path, "review", conflict, target, digest)
            continue

        key = tuple(name_key(component) for component in relative)
        previous = proposed.setdefault(key, path)
        if previous.name != filename:
            conflict = "Another file in this scan has the same proposed destination"
            items[previous.name] = replace(items[previous.name], status="review", reason=conflict)
            items[filename] = PreviewItem(path, "review", conflict, target, digest)
        else:
            items[filename] = PreviewItem(path, "ready", reason, target, digest)
    _check_cancel(cancel)
    return sorted(items.values(), key=lambda item: (name_key(item.source.name), item.source.name))
