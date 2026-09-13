"""
schema.py
-----------

Creates the database schema.
"""

from backend.database.database import get_connection
from backend.utils import get_logger

logger = get_logger(__name__)


def create_tables():
    """
    Create all database tables if they do not already exist.
    """

    logger.info("Creating database tables...")

    connection = get_connection()
    try:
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

        # =====================================================
        # INDEXES FOR FAST QUERYING
        # =====================================================
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_files_extension ON files(extension)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_files_parent ON files(parent)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_files_name ON files(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_folders_parent ON folders(parent)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_folders_name ON folders(name)")

        connection.commit()
    finally:
        connection.close()

    logger.info("Database tables created successfully.")

    