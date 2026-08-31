"""PostgreSQL database service for LDM System."""

import os
from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool
from contextlib import contextmanager

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://ldm:ldm@localhost:5432/ldm"
)

# Create engine with connection pooling
engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    pool_size=20,
    max_overflow=40,
    pool_pre_ping=True,  # Verify connections before use
    echo=False,
)


@contextmanager
def get_db_connection():
    """Get a database connection from the pool."""
    connection = engine.connect()
    try:
        yield connection
    finally:
        connection.close()


def init_db():
    """Initialize database tables."""
    with get_db_connection() as conn:
        # Check if tables exist
        result = conn.execute(
            text("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_name = 'files'
                )
            """)
        )
        if not result.scalar():
            # Tables don't exist, they'll be created by init_db.sql
            pass


def get_connection_pool_status():
    """Get connection pool status."""
    return {
        "pool_size": engine.pool.size(),
        "checked_in": engine.pool.checkedout(),
    }
