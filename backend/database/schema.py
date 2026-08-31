"""
schema.py
-----------

Creates the database schema.
"""

from backend.database.database import get_connection


def create_tables():
    """
    Create all database tables if they do not already exist.
    """

    print("Creating database tables...")

    connection = get_connection()
    cursor = connection.cursor()

    # =====================================================
    # FILES TABLE
    # =====================================================
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS files (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            extension TEXT,

            path TEXT UNIQUE,

            parent TEXT,

            size INTEGER,

            created_at TEXT,

            modified_at TEXT,

            indexed_at TEXT
        )
    """)

    # =====================================================
    # FOLDERS TABLE
    # =====================================================
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS folders (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            path TEXT UNIQUE,

            parent TEXT,

            created_at TEXT,

            modified_at TEXT,

            indexed_at TEXT
        )
    """)

    connection.commit()
    connection.close()

    print("Database tables created successfully.")

    