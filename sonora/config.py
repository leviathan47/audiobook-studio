"""Where Sonora keeps things, and the limits it works within."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    data_dir: Path
    legacy_output_dir: Path
    frontend_dir: Path
    max_upload_bytes: int = 200 * 1024 * 1024
    max_asset_bytes: int = 200 * 1024 * 1024
    max_unpacked_bytes: int = 800 * 1024 * 1024

    @property
    def database(self) -> Path:
        return self.data_dir / "sonora.db"

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def piper_dir(self) -> Path:
        return self.data_dir / "voices" / "piper"

    @property
    def kokoro_dir(self) -> Path:
        return self.data_dir / "voices" / "kokoro"

    @property
    def painting_dir(self) -> Path:
        """Shared by every copy of Sonora on this computer, because it is large."""
        return Path(os.environ.get("SONORA_PAINTING_DIR") or _home(self.data_dir) / "painting")

    @property
    def ocr_dir(self) -> Path:
        return self.data_dir / "reading"

    def project_dir(self, project_id: str) -> Path:
        return self.projects_dir / project_id

    def create_folders(self) -> None:
        for folder in (self.projects_dir, self.cache_dir, self.logs_dir, self.piper_dir, self.kokoro_dir):
            folder.mkdir(parents=True, exist_ok=True)


def _home(otherwise: Path) -> Path:
    """Sonora's own folder in Windows. A newer download of Sonora then finds the same books."""
    local = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None
    return Path(local) / "Sonora" if local else otherwise


def load_config() -> Config:
    beside = ROOT / "data"  # where the first versions kept books, and where they stay if they are there
    chosen = os.environ.get("SONORA_DATA_DIR") or (beside if beside.is_dir() else _home(ROOT) / "data")
    return Config(
        data_dir=Path(chosen).resolve(),
        legacy_output_dir=Path(os.environ.get("SONORA_LEGACY_DIR") or ROOT / "output").resolve(),
        frontend_dir=ROOT / "frontend" / "dist",
    )
