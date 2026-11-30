"""Validation for names that may become folder components or logical tags."""

from __future__ import annotations

import json
import unicodedata
from importlib.resources import as_file, files
from pathlib import Path

MAX_NAME_BYTES = 100
MAX_ENTRIES_PER_LEVEL = 100
_WINDOWS_DEVICES = {
    "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
    *(f"{prefix}{digit}" for prefix in ("COM", "LPT") for digit in "123456789¹²³"),
}


def validate_name(value: object, *, max_bytes: int = MAX_NAME_BYTES) -> str:
    """Return a portable folder component, rejecting ambiguous or unsafe names."""
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or value.endswith(".")
        or any(char in '<>:"/\\|?*' or unicodedata.category(char).startswith("C")
               for char in value)
        or value.split(".", 1)[0].rstrip().upper() in _WINDOWS_DEVICES
        or len(value.encode("utf-8")) > max_bytes
    ):
        raise ValueError(f"Invalid taxonomy name: {value!r}")
    return value


def validate_taxonomy(raw: object) -> dict[str, list[str]]:
    if not isinstance(raw, dict) or not 1 <= len(raw) <= MAX_ENTRIES_PER_LEVEL:
        raise ValueError("Taxonomy must be a non-empty object with at most 100 categories")
    result: dict[str, list[str]] = {}
    category_keys: set[str] = set()
    for category, children in raw.items():
        name = validate_name(category)
        key = name_key(name)
        if key in category_keys:
            raise ValueError(f"Duplicate category: {name}")
        category_keys.add(key)
        if not isinstance(children, list) or len(children) > MAX_ENTRIES_PER_LEVEL:
            raise ValueError(f"Expected at most 100 subcategories for {name}")
        child_names = [validate_name(child) for child in children]
        if len({name_key(child) for child in child_names}) != len(child_names):
            raise ValueError(f"Duplicate subcategory for {name}")
        result[name] = child_names
    return result


def name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load_taxonomy(path: Path | str) -> dict[str, list[str]]:
    """Load the bundled starter taxonomy JSON and reject duplicate keys."""
    with Path(path).open("rb") as source:
        data = source.read(256 * 1024 + 1)
    if len(data) > 256 * 1024:
        raise ValueError("Taxonomy file exceeds 256 KiB")
    return validate_taxonomy(json.loads(data, object_pairs_hook=_unique_object))


def starter_taxonomy() -> dict[str, list[str]]:
    """Read the same starter taxonomy from an installed package or source checkout."""
    try:
        defaults = files("download_organizer.defaults")
    except ModuleNotFoundError as error:
        if error.name != "download_organizer.defaults":
            raise
        return load_taxonomy(Path(__file__).resolve().parents[3] / "config" / "taxonomy.json")
    with as_file(defaults.joinpath("taxonomy.json")) as path:
        return load_taxonomy(path)
