"""
database.py
----------------

Handles the SQLite database connection.
"""

import sqlite3
from pathlib import Path

# Database file - use absolute path to avoid issues when server starts from different directory
DATABASE_PATH = Path(__file__).resolve().parent / "ldm.db"


def get_connection():
    """
    Create and return a SQLite connection.
    """

    connection = sqlite3.connect(DATABASE_PATH)

    # Return rows like dictionaries
    connection.row_factory = sqlite3.Row

    return connection