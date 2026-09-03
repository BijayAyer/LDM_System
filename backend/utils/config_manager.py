"""
ConfigManager - OS-aware application configuration and data directories.

Manages platform-specific paths for LDM System application support, models,
and user data. Replaces static .env dependencies with dynamic OS-standard
directories (~/Library/Application Support/LDM_System on macOS).
"""

import os
import sys
import json
from pathlib import Path
from typing import Optional


class ConfigManager:
    """
    Centralized configuration manager for OS-aware paths.

    Provides consistent access to:
    - Application Support directory (data, indexes, config)
    - Models directory (external GGUF files)
    - Watch directories (user-selected folders to monitor)
    - Dynamic configuration (port, host, logging)
    """

    # Application name
    APP_NAME = "LDM_System"

    # Singleton instance
    _instance: Optional["ConfigManager"] = None

    def __init__(self):
        """Initialize ConfigManager with OS-specific paths."""
        self._app_support_dir = self._get_app_support_dir()
        self._models_dir = self._app_support_dir / "models"
        self._data_dir = self._app_support_dir / "data"
        self._config_file = self._app_support_dir / "config.json"
        self._port_file = self._app_support_dir / ".port"

        # Ensure directories exist
        self._app_support_dir.mkdir(parents=True, exist_ok=True)
        self._models_dir.mkdir(parents=True, exist_ok=True)
        self._data_dir.mkdir(parents=True, exist_ok=True)

        # Load configuration from file, or use defaults
        self._config = self._load_config()

    @classmethod
    def get_instance(cls) -> "ConfigManager":
        """Get or create the singleton ConfigManager instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @staticmethod
    def _get_app_support_dir() -> Path:
        """
        Get platform-specific application support directory.

        - macOS: ~/Library/Application Support/LDM_System
        - Linux: ~/.local/share/LDM_System
        - Windows: %APPDATA%\\LDM_System
        """
        if sys.platform == "darwin":
            # macOS
            base = Path.home() / "Library" / "Application Support"
        elif sys.platform == "linux":
            # Linux
            base = Path.home() / ".local" / "share"
        elif sys.platform == "win32":
            # Windows
            appdata = os.getenv("APPDATA")
            if appdata:
                base = Path(appdata)
            else:
                base = Path.home() / "AppData" / "Roaming"
        else:
            # Fallback for unknown platforms
            base = Path.home() / ".config"

        return base / ConfigManager.APP_NAME

    def _load_config(self) -> dict:
        """Load configuration from config.json or return defaults."""
        if self._config_file.exists():
            try:
                with open(self._config_file, "r") as f:
                    return json.load(f)
            except Exception:
                # If config is corrupted, use defaults
                pass

        # Return default configuration
        return self._get_default_config()

    @staticmethod
    def _get_default_config() -> dict:
        """Get default configuration values."""
        return {
            "host": os.getenv("SERVER_HOST", "127.0.0.1"),
            "port": int(os.getenv("SERVER_PORT", "0")),  # 0 = dynamic port selection
            "log_level": os.getenv("LOG_LEVEL", "INFO"),
            "watch_directories": [
                d.strip()
                for d in os.getenv(
                    "WATCH_DIRECTORIES",
                    f"{Path.home() / 'Downloads'},"
                    f"{Path.home() / 'Documents'},"
                    f"{Path.home() / 'Desktop'}"
                ).split(",")
                if d.strip()
            ],
            "embedding_model": os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
            "max_workers": int(os.getenv("MAX_WORKERS", "4")),
            "cache_ttl_seconds": int(os.getenv("CACHE_TTL_SECONDS", "300")),
            "lm_studio_base_url": os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1"),
            "model_name": os.getenv("MODEL_NAME", "qwen3-vl-8b-instruct"),
            "api_key": os.getenv("API_KEY", ""),
            "rate_limit_per_minute": int(os.getenv("RATE_LIMIT_PER_MINUTE", "60")),
        }

    def save_config(self) -> None:
        """Persist configuration to config.json."""
        try:
            with open(self._config_file, "w") as f:
                json.dump(self._config, f, indent=2)
        except Exception as e:
            print(f"Warning: Failed to save config: {e}")

    # =========================================================================
    # DIRECTORY PROPERTIES
    # =========================================================================

    @property
    def app_support_dir(self) -> Path:
        """Get application support directory."""
        return self._app_support_dir

    @property
    def models_dir(self) -> Path:
        """Get models directory (external GGUF files)."""
        return self._models_dir

    @property
    def data_dir(self) -> Path:
        """Get data directory (SQLite, FAISS indexes, conversation history)."""
        return self._data_dir

    @property
    def db_path(self) -> Path:
        """Get SQLite database path."""
        return self._data_dir / "ldm.db"

    @property
    def faiss_index_path(self) -> Path:
        """Get FAISS index directory."""
        return self._data_dir / "faiss_index"

    @property
    def port_file(self) -> Path:
        """Get port lockfile path (for backend to write dynamic port)."""
        return self._port_file

    @property
    def config_file(self) -> Path:
        """Get config.json path."""
        return self._config_file

    # =========================================================================
    # CONFIGURATION PROPERTIES
    # =========================================================================

    @property
    def host(self) -> str:
        """Get backend host (default: 127.0.0.1 for local-only)."""
        return self._config.get("host", "127.0.0.1")

    @property
    def port(self) -> int:
        """Get backend port (0 = dynamic selection)."""
        return self._config.get("port", 0)

    @property
    def log_level(self) -> str:
        """Get logging level."""
        return self._config.get("log_level", "INFO")

    @property
    def watch_directories(self) -> list[str]:
        """Get list of directories to watch/index."""
        dirs = self._config.get("watch_directories", [])
        # Expand ~ to home directory
        return [os.path.expanduser(d) for d in dirs]

    @property
    def embedding_model(self) -> str:
        """Get embedding model name."""
        return self._config.get("embedding_model", "all-MiniLM-L6-v2")

    @property
    def max_workers(self) -> int:
        """Get max number of worker threads."""
        return self._config.get("max_workers", 4)

    @property
    def cache_ttl_seconds(self) -> int:
        """Get cache TTL in seconds."""
        return self._config.get("cache_ttl_seconds", 300)

    # =========================================================================
    # CONFIGURATION SETTERS
    # =========================================================================

    def set_port(self, port: int) -> None:
        """Set backend port."""
        self._config["port"] = port
        self.save_config()

    def set_watch_directories(self, directories: list[str]) -> None:
        """Set directories to watch/index."""
        self._config["watch_directories"] = directories
        self.save_config()

    def set_log_level(self, level: str) -> None:
        """Set logging level."""
        self._config["log_level"] = level
        self.save_config()

    def set_embedding_model(self, model: str) -> None:
        """Set embedding model name."""
        self._config["embedding_model"] = model
        self.save_config()

    # =========================================================================
    # PORT FILE MANAGEMENT (for backend-to-frontend communication)
    # =========================================================================

    def write_port_to_file(self, port: int) -> None:
        """
        Write dynamically-assigned port to lockfile.

        Called by backend after binding to tell frontend which port to use.
        """
        try:
            with open(self._port_file, "w") as f:
                f.write(str(port))
        except Exception as e:
            print(f"Warning: Failed to write port file: {e}")

    def read_port_from_file(self) -> Optional[int]:
        """
        Read dynamically-assigned port from lockfile.

        Called by frontend to discover which port the backend is listening on.
        Returns None if file doesn't exist or is unreadable.
        """
        try:
            if self._port_file.exists():
                with open(self._port_file, "r") as f:
                    port_str = f.read().strip()
                    if port_str.isdigit():
                        return int(port_str)
        except Exception:
            pass
        return None

    def remove_port_file(self) -> None:
        """Remove port lockfile (on backend shutdown)."""
        try:
            if self._port_file.exists():
                self._port_file.unlink()
        except Exception:
            pass

    # =========================================================================
    # UTILITY METHODS
    # =========================================================================

    def ensure_directories(self) -> None:
        """Ensure all required directories exist."""
        self._app_support_dir.mkdir(parents=True, exist_ok=True)
        self._models_dir.mkdir(parents=True, exist_ok=True)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self.faiss_index_path.mkdir(parents=True, exist_ok=True)

    def get_status(self) -> dict:
        """Get current configuration status."""
        return {
            "app_support_dir": str(self._app_support_dir),
            "models_dir": str(self._models_dir),
            "data_dir": str(self._data_dir),
            "db_path": str(self.db_path),
            "host": self.host,
            "port": self.port,
            "log_level": self.log_level,
            "watch_directories": self.watch_directories,
            "embedding_model": self.embedding_model,
            "max_workers": self.max_workers,
        }
