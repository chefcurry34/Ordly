"""Dry-run configuration and persisted desktop folder choices."""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

_SETTINGS_LIMIT = 256 * 1024


@dataclass(frozen=True, slots=True)
class FolderPreferences:
    source_directory: Path | None = None
    destination_directory: Path | None = None

    @classmethod
    def load(cls, path: Path) -> "FolderPreferences":
        try:
            with path.open("rb") as stream:
                data = stream.read(_SETTINGS_LIMIT + 1)
        except FileNotFoundError:
            return cls()
        if len(data) > _SETTINGS_LIMIT:
            raise ValueError("Saved folder settings exceed 256 KiB")
        raw = json.loads(data)
        if not isinstance(raw, dict):
            raise ValueError("Saved folder settings must be a JSON object")
        return cls(
            _optional_folder(raw.get("source_directory")),
            _optional_folder(raw.get("destination_directory")),
        )

    def save(self, path: Path) -> None:
        data = {
            field: str(folder) if folder is not None else None
            for field, folder in (
                ("source_directory", self.source_directory),
                ("destination_directory", self.destination_directory),
            )
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False
            ) as stream:
                temporary_path = Path(stream.name)
                json.dump(data, stream, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            temporary_path.replace(path)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)


def _optional_folder(value: object) -> Path | None:
    if value is None:
        return None
    if isinstance(value, str) and "\0" not in value:
        path = Path(value)
        if path.is_absolute():
            return path
    raise ValueError("Saved folder paths must be absolute")


@dataclass(frozen=True, slots=True)
class Settings:
    source_directory: Path
    destination_directory: Path
    model: Literal["qwen3:1.7b", "qwen3:4b"] = "qwen3:1.7b"
    confidence_threshold: float = 0.8
    dry_run: Literal[True] = True

    def __post_init__(self) -> None:
        if not all(path.expanduser().is_absolute() for path in (
            self.source_directory, self.destination_directory
        )):
            raise ValueError("Select absolute paths for the source and destination folders")
        if self.model not in {"qwen3:1.7b", "qwen3:4b"}:
            raise ValueError("Select one of the supported local models")
        if not 0 <= self.confidence_threshold <= 1:
            raise ValueError("Confidence threshold must be between 0 and 1")
        if self.dry_run is not True:
            raise ValueError("Ordly currently supports dry-run only")
