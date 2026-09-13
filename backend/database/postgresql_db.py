"""PostgreSQL database service for LDM System."""

import os
from contextlib import contextmanager
from pathlib import Path

try:
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import QueuePool
    SQLALCHEMY_AVAILABLE = True
except ImportError:
    SQLALCHEMY_AVAILABLE = False
    create_engine = None
    text = None
    QueuePool = None

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://ldm:ldm@localhost:5432/ldm"
)

# Create engine with connection pooling if SQLAlchemy is installed
if SQLALCHEMY_AVAILABLE:
    engine = create_engine(
        DATABASE_URL,
        poolclass=QueuePool,
        pool_size=20,
        max_overflow=40,
        pool_pre_ping=True,  # Verify connections before use
        echo=False,
    )
else:
    engine = None


@contextmanager
def get_db_connection():
    """Get a database connection from the pool."""
    if not SQLALCHEMY_AVAILABLE or engine is None:
        raise RuntimeError(
            "SQLAlchemy is not installed or PostgreSQL engine is not initialized."
        )
    connection = engine.connect()
    try:
        yield connection
    finally:
        connection.close()


def init_db():
    """Initialize database tables if PostgreSQL engine is available."""
    if not SQLALCHEMY_AVAILABLE or engine is None:
        return

    try:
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
                # Execute init_db.sql if available
                sql_path = Path(__file__).resolve().parents[2] / "init_db.sql"
                if sql_path.exists():
                    sql_content = sql_path.read_text()
                    conn.execute(text(sql_content))
                    conn.commit()
    except Exception as e:
        print(f"PostgreSQL init_db warning: {e}")


def get_connection_pool_status():
    """Get connection pool status."""
    if not SQLALCHEMY_AVAILABLE or engine is None:
        return {
            "status": "disabled",
            "reason": "SQLAlchemy is not installed or engine is not initialized",
        }

    return {
        "status": "active",
        "pool_size": engine.pool.size(),
        "checked_in": engine.pool.checkedin(),
        "checked_out": engine.pool.checkedout(),
    }

