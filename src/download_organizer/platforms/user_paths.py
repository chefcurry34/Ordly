"""Resolve per-user application paths without creating directories."""

from dataclasses import dataclass
from pathlib import Path

from platformdirs import PlatformDirs


@dataclass(frozen=True, slots=True)
class UserPaths:
    config: Path
    data: Path
    state: Path
    logs: Path

    @property
    def settings(self) -> Path:
        return self.config / "settings.json"

    @property
    def database(self) -> Path:
        return self.data / "organizer.sqlite3"


def user_paths() -> UserPaths:
    directories = PlatformDirs("Ordly", appauthor=False)
    return UserPaths(
        config=directories.user_config_path,
        data=directories.user_data_path,
        state=directories.user_state_path,
        logs=directories.user_log_path,
    )
