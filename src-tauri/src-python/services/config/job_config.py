# Notes: .agents/pymap/services/config/job_config.md

# [I/O] Import necessary libraries for JSON handling and file path management
import json
from pathlib import Path
from typing import Union, Any, Dict, Final, Optional

# [Utility] Import the logging setup for consistent logging across services
from services.logger.logger import setup_logger
from services.config.upscaled_images import apply_upscaled_images

logger = setup_logger("JobConfigManager")


def _absolute(value: Any, anchor: Path) -> Any:
    """`value` as an absolute path anchored at `anchor` when it is a relative path string; anything else is returned as it is."""
    if not isinstance(value, str) or not value.strip():
        return value
    path = Path(value).expanduser()
    if path.is_absolute():
        return value
    return str((anchor / path).resolve())


def _absolute_each(value: Any, anchor: Path) -> Any:
    """`_absolute` for one path or for every path in a list."""
    if isinstance(value, list):
        return [_absolute(v, anchor) for v in value]
    return _absolute(value, anchor)


# [Core] JobConfigManager Singleton Class
class JobConfigManager:

    _instance = None

    # [Config] Singleton pattern to ensure only one instance exists
    def __new__(cls, config_path=None):
        if cls._instance is None:
            cls._instance = super(JobConfigManager, cls).__new__(cls)
        return cls._instance

    # [Config] Initialize the JobConfigManager with a configuration path
    def __init__(self, config_path: Optional[Union[str, Path]] = None) -> None:
        if getattr(self, "_initialized", False) and not config_path:
            return

        # Update path only if explicitly provided, otherwise keep existing or fall back
        if config_path:
            self.config_path = Path(config_path).resolve()
        elif not getattr(self, "config_path", None):
            self.config_path = Path("job_config.json").resolve()

        if not hasattr(self, "data"):
            self.data: Dict[str, Any] = {}

        if self.config_path.exists():
            self.load()

        self._initialized = True

    # [Util/IO] Load the JSON configuration file into memory
    def load(self) -> None:
        if not self.config_path.exists():
            logger.error(f"Config file not found at: {self.config_path}")
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            logger.info(f"Successfully loaded configuration from {self.config_path}")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode JSON from {self.config_path}: {e}")
            raise

        self.use(data)

    def use(self, data: Dict[str, Any]) -> None:
        """Takes `data` as the contents of `config_path`, which need not exist."""
        self.data = data
        self._resolve_relative_paths()
        # Upscaled photo copies, in memory only.
        apply_upscaled_images(self.data, self.config_path.parent)

    _PATH_KEYS_TOP: Final = ("thumbnail_path",)
    _PATH_KEYS_WAYPOINT: Final = ("images", "popup_image", "popup_video", "videos", "customMarker")

    def _resolve_relative_paths(self) -> None:
        anchor = self.config_path.parent

        directory_path = self.data.get("directory_path")
        self.data["directory_path"] = (
            _absolute(directory_path, anchor) if directory_path else str(anchor)
        )

        for key in self._PATH_KEYS_TOP:
            if key in self.data:
                self.data[key] = _absolute_each(self.data[key], anchor)

        source_files = self.data.get("source_files")
        if isinstance(source_files, dict):
            for key, value in source_files.items():
                source_files[key] = _absolute_each(value, anchor)

        points = list(self.data.get("waypoints") or [])
        for key in ("start_point", "end_point"):
            point = self.data.get(key)
            if isinstance(point, dict):
                points.append(point)
        for point in points:
            if not isinstance(point, dict):
                continue
            for key in self._PATH_KEYS_WAYPOINT:
                if key in point:
                    point[key] = _absolute_each(point[key], anchor)

    # [Util/Config] Accessor methods for configuration properties
    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    # [Util/Config] Retrieve project settings (fps, duration, etc.)
    def get_settings(self) -> Dict[str, Any]:
        return self.data.get("settings", {})

    # [Util/Config] Retrieve the entire configuration data
    def to_dict(self) -> Dict[str, Any]:
        return self.data