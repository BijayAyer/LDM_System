"""
database_service.py

Database operations for the Local Directory Management System.

Responsibilities:
- Read indexed files
- Insert new files
- Update file metadata
- Delete file records
- Index a directory into SQLite

Important:
- Does NOT modify the database schema.
- Does NOT modify the files table structure.
- Avoids importing file_service at module import time.
"""

import os


from backend.database.database import get_connection


# ==========================================================
# EXCLUDED DIRECTORIES
# ==========================================================

EXCLUDED_DIRECTORIES = {
    "LDM_System",

    "tf-env",
    "venv",
    ".venv",
    "env",
    ".env",

    "__pycache__",

    ".git",

    "node_modules",

    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


# ==========================================================
# EXCLUDED FILES
# ==========================================================

EXCLUDED_FILES = {
    "ldm.db",

    "faiss.index",
    "metadata.json",
}


# ==========================================================
# PATH EXCLUSION CHECK
# ==========================================================

def is_excluded_path(
    file_path: str,
) -> bool:
    """
    Check whether a file or directory should be excluded.

    A path is excluded when:

    1. Any directory component is in EXCLUDED_DIRECTORIES.
    2. The filename is in EXCLUDED_FILES.
    """

    path = os.path.abspath(
        file_path
    )

    # ------------------------------------------------------
    # Check directory components
    # ------------------------------------------------------

    parts = os.path.normpath(
        path
    ).split(os.sep)

    for part in parts:

        if part in EXCLUDED_DIRECTORIES:
            return True

    # ------------------------------------------------------
    # Check filename
    # ------------------------------------------------------

    filename = os.path.basename(
        path
    )

    if filename in EXCLUDED_FILES:
        return True

    return False


# ==========================================================
# GET ALL FILES
# ==========================================================

def get_all_files() -> list[dict]:
    """
    Get all indexed files from the database.

    Returns:
        A list of normal dictionaries instead of sqlite3.Row
        objects.

    This is important because other services use:

        file_info.get("path")

    sqlite3.Row does not provide .get().
    """

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            SELECT *
            FROM files
            """
        )

        rows = cursor.fetchall()

        # --------------------------------------------------
        # Convert sqlite3.Row → dict
        # --------------------------------------------------

        return [
            dict(row)
            for row in rows
        ]

    finally:

        connection.close()


# ==========================================================
# COUNT INDEXED FILES
# ==========================================================

def count_indexed_files() -> int:
    """
    Return the total number of files currently indexed
    in the SQLite files table.
    """

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT COUNT(*) AS count
            FROM files
            """
        )

        row = cursor.fetchone()

        return int(row["count"])

    finally:
        connection.close()

# ==========================================================
# INSERT FILE
# ==========================================================

def insert_file(
    file_info: dict,
) -> bool:
    """
    Insert a new file into the files table.

    Args:
        file_info:
            Dictionary containing file metadata.

    Returns:
        True when inserted successfully.
        False when the file already exists.
    """

    file_path = file_info.get(
        "path"
    )

    if not file_path:
        raise ValueError(
            "File path is required."
        )

    file_path = os.path.abspath(
        file_path
    )

    # ------------------------------------------------------
    # Safety: don't insert excluded files
    # ------------------------------------------------------

    if is_excluded_path(
        file_path
    ):
        return False

    connection = get_connection()
    cursor = connection.cursor()

    try:

        # --------------------------------------------------
        # Check whether file already exists
        # --------------------------------------------------

        cursor.execute(
            """
            SELECT path
            FROM files
            WHERE path = ?
            LIMIT 1
            """,
            (
                file_path,
            ),
        )

        existing = cursor.fetchone()

        if existing:

            return False

        # --------------------------------------------------
        # Insert
        # --------------------------------------------------

        cursor.execute(
            """
            INSERT INTO files (
                name,
                extension,
                path,
                parent,
                size,
                created_at,
                modified_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                file_info.get("name"),
                file_info.get("extension"),
                file_path,
                file_info.get("parent"),
                file_info.get("size", 0),
                file_info.get("created_at"),
                file_info.get("modified_at"),
            ),
        )

        connection.commit()

        return True

    finally:

        connection.close()


# ==========================================================
# UPDATE FILE METADATA
# ==========================================================

def update_file_metadata(
    file_path: str,
) -> bool:
    """
    Update metadata for an existing file.

    The filesystem is read again so the database receives
    the current size and modification time.

    Args:
        file_path:
            Absolute path of the file.

    Returns:
        True when a database record was updated.
        False when no matching record exists.
    """

    file_path = os.path.abspath(
        file_path
    )

    # ------------------------------------------------------
    # Safety checks
    # ------------------------------------------------------

    if is_excluded_path(
        file_path
    ):
        return False

    if not os.path.isfile(
        file_path
    ):
        return False

    # ------------------------------------------------------
    # Get filesystem metadata
    # ------------------------------------------------------

    stat = os.stat(
        file_path
    )

    name = os.path.basename(
        file_path
    )

    extension = os.path.splitext(
        name
    )[1].lower()

    parent = os.path.dirname(
        file_path
    )

    size = stat.st_size

    created_at = getattr(
        stat,
        "st_birthtime",
        stat.st_ctime,
    )

    modified_at = stat.st_mtime

    # ------------------------------------------------------
    # Update database
    # ------------------------------------------------------

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            UPDATE files
            SET
                name = ?,
                extension = ?,
                parent = ?,
                size = ?,
                created_at = ?,
                modified_at = ?
            WHERE path = ?
            """,
            (
                name,
                extension,
                parent,
                size,
                created_at,
                modified_at,
                file_path,
            ),
        )

        connection.commit()

        return cursor.rowcount > 0

    finally:

        connection.close()


# ==========================================================
# DELETE FILE RECORD
# ==========================================================

def delete_file_record(
    file_path: str,
) -> bool:
    """
    Delete a file record from SQLite.

    IMPORTANT:
    This only removes the database record.

    It does NOT delete the physical file.

    RAG removal is handled separately by rag_service.
    """

    file_path = os.path.abspath(
        file_path
    )

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            DELETE FROM files
            WHERE path = ?
            """,
            (
                file_path,
            ),
        )

        connection.commit()

        return cursor.rowcount > 0

    finally:

        connection.close()


# ==========================================================
# INDEX FOLDER
# ==========================================================

def index_folder(
    directory_path: str,
):
    """
    Bring a directory fully up to date: SQLite AND the RAG
    vector store.

    HISTORY / WHY THIS CHANGED:
    This used to only insert brand-new files via insert_file(),
    which no-ops (returns False) for any path already present
    in SQLite -- so editing an already-indexed file was silently
    ignored: no SQLite UPDATE, and no RAG re-embedding, because
    this function never called into rag_service at all.

    index_folder() now delegates to apply_file_sync(), which
    detects new/modified/missing files (via size + mtime) and
    drives both SQLite and FAISS accordingly. This keeps
    "index a folder" and "sync a folder" behaving the same way,
    so callers (API endpoints, agent tools, the file watcher)
    can't accidentally pick the insert-only path and end up with
    stale RAG results after an edit.

    IMPORTANT:
    sync_service is imported lazily inside this function.

    sync_service imports database_service at module load time,
    so importing sync_service back at the top of this file would
    create a circular import. Lazy import avoids that, the same
    way scan_directory used to be imported lazily here.
    """

    directory_path = os.path.abspath(
        directory_path
    )

    if not os.path.isdir(
        directory_path
    ):
        raise FileNotFoundError(
            f"Directory does not exist: "
            f"{directory_path}"
        )

    # ------------------------------------------------------
    # IMPORTANT:
    # Lazy import
    #
    # Do NOT move this import to the top of this file.
    # ------------------------------------------------------

    from backend.services.sync_service import (
        apply_file_sync,
    )

    sync_result = apply_file_sync(
        directory_path
    )

    # ------------------------------------------------------
    # Return result
    #
    # Keeps the original field names (directory, scanned,
    # inserted, skipped) for backward compatibility with
    # existing callers, while also surfacing the full sync
    # breakdown (new/modified/missing, SQLite + RAG counts)
    # for anything that wants it.
    # ------------------------------------------------------

    scanned = (
        sync_result.get("new_inserted", 0)
        + sync_result.get("modified_updated", 0)
        + sync_result.get("unchanged", 0)
    )

    skipped = (
        sync_result.get("unchanged", 0)
        + len(sync_result.get("errors", []))
    )

    return {
        "directory": directory_path,
        "scanned": scanned,
        "inserted": sync_result.get("new_inserted", 0),
        "skipped": skipped,
        "sync_result": sync_result,
    }