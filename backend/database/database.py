"""
database.py
----------------

Handles the SQLite database connection with production-grade WAL mode,
configurable paths, and busy timeouts for concurrency.
"""

import os
import sqlite3
from pathlib import Path

# Allow DB path to be overridden via environment variable (e.g., for Docker persistent volume)
_DEFAULT_DB_PATH = Path(__file__).resolve().parent / "ldm.db"
DATABASE_PATH = Path(os.getenv("SQLITE_DB_PATH", os.getenv("LDM_DB_PATH", str(_DEFAULT_DB_PATH)))).resolve()


def get_connection():
    """
    Create and return a SQLite connection with WAL mode and busy timeout enabled.
    """
    # Ensure parent directory exists
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30.0,  # Wait up to 30s for locks to clear instead of failing immediately
        check_same_thread=False,
    )

    # Enable WAL mode for high concurrency (readers do not block writers)
    connection.execute("PRAGMA journal_mode=WAL;")
    # Set busy timeout in SQLite engine as well
    connection.execute("PRAGMA busy_timeout=5000;")
    # Enforce foreign key constraints
    connection.execute("PRAGMA foreign_keys=ON;")

    # Return rows like dictionaries
    connection.row_factory = sqlite3.Row

    return connection