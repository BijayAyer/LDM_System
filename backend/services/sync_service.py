"""
sync_service.py

Synchronizes:

Filesystem
    ↓
SQLite file index
    ↓
RAG vector store

Handles:
- New files
- Modified files
- Deleted files
- Unchanged files

RAG synchronization:
- New → add to FAISS
- Modified → remove old chunks + re-index
- Deleted → remove chunks from FAISS
- Unchanged → skip
"""

from pathlib import Path

from backend.services.database_service import (
    get_all_files,
    insert_file,
    update_file_metadata,
    delete_file_record,
)

from backend.services.file_service import scan_directory

from backend.rag.rag_service import rag_service


# ==========================================================
# EXCLUDED DIRECTORIES
# ==========================================================

EXCLUDED_DIRECTORIES = {
    # LDM project itself
    "LDM_System",

    # Python virtual environments
    "tf-env",
    "venv",
    ".venv",
    "env",
    ".env",

    # Python/cache directories
    "__pycache__",

    # Git
    ".git",

    # Node
    "node_modules",

    # Common build/cache directories
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


# ==========================================================
# EXCLUDED FILES
# ==========================================================

EXCLUDED_FILES = {
    # LDM database
    "ldm.db",

    # RAG vector store
    "faiss.index",
    "metadata.json",
}


# ==========================================================
# PATH EXCLUSION CHECK
# ==========================================================

def is_excluded_path(file_path: str) -> bool:
    """
    Determine whether a filesystem path should be ignored.

    A file is excluded when:

    - It is inside an excluded directory
    - Its filename is explicitly excluded

    NOTE: Uses .absolute() rather than .resolve(). .resolve() follows
    symlinks to their target, which for things like virtualenv
    bin/python symlinks means the resolved path can land OUTSIDE the
    excluded directory (e.g. tf-env/bin/python3 -> the real system
    Python somewhere else entirely). That breaks exclusion matching
    and, downstream, breaks the relative_to() containment check in
    sync_file_index, causing those files to be treated as "new" on
    every single run. .absolute() normalizes the path without
    following symlinks, so exclusion matching stays correct.
    """

    path = Path(file_path).absolute()

    # ------------------------------------------------------
    # Check directories
    # ------------------------------------------------------

    for part in path.parts:

        if part in EXCLUDED_DIRECTORIES:
            return True

    # ------------------------------------------------------
    # Check filename
    # ------------------------------------------------------

    if path.name in EXCLUDED_FILES:
        return True

    return False


# ==========================================================
# FILE STATE
# ==========================================================

def get_file_state(file_path: str) -> dict:
    """
    Get the current filesystem state of a file.
    """

    path = Path(file_path).absolute()

    stat = path.stat()

    return {
        "path": str(path),
        "size": stat.st_size,
        "modified_at": stat.st_mtime,
    }


# ==========================================================
# CHANGE DETECTION
# ==========================================================

def file_changed(
    stored_file: dict,
    current_file: dict,
) -> bool:
    """
    Determine whether a file changed.

    Comparison uses:

    1. File size
    2. Modification timestamp
    """

    try:

        stored_size = int(
            stored_file.get(
                "size",
                0,
            )
        )

        current_size = int(
            current_file.get(
                "size",
                0,
            )
        )

        stored_modified_at = float(
            stored_file.get(
                "modified_at",
                0,
            )
        )

        current_modified_at = float(
            current_file.get(
                "modified_at",
                0,
            )
        )

    except (
        TypeError,
        ValueError,
    ):

        # If metadata cannot be parsed,
        # consider the file modified.
        return True

    # ------------------------------------------------------
    # File size changed
    # ------------------------------------------------------

    if stored_size != current_size:
        return True

    # ------------------------------------------------------
    # Modification time changed
    # ------------------------------------------------------

    TIMESTAMP_TOLERANCE = 1.0

    if abs(
        stored_modified_at
        - current_modified_at
    ) > TIMESTAMP_TOLERANCE:

        return True

    return False


# ==========================================================
# DETECT FILE CHANGES
# ==========================================================

def sync_file_index(
    directory_path: str,
) -> dict:
    """
    Compare SQLite records with the current filesystem.

    Detects:

    - New files
    - Modified files
    - Missing files
    - Unchanged files

    This function ONLY detects changes.

    It does not modify:
    - SQLite
    - FAISS
    - metadata.json
    """

    directory = Path(
        directory_path
    ).absolute()

    # ------------------------------------------------------
    # Validate directory
    # ------------------------------------------------------

    if not directory.is_dir():

        raise FileNotFoundError(
            f"Directory does not exist: {directory}"
        )

    # ------------------------------------------------------
    # Load database records
    # ------------------------------------------------------

    indexed_files = get_all_files()

    indexed_by_path = {}

    for file_info in indexed_files:

        stored_path = file_info.get(
            "path"
        )

        if not stored_path:
            continue

        file_path = Path(
            stored_path
        ).absolute()

        # --------------------------------------------------
        # Ignore excluded database records
        # --------------------------------------------------

        if is_excluded_path(
            str(file_path)
        ):
            continue

        # --------------------------------------------------
        # Only consider files inside
        # requested directory
        # --------------------------------------------------

        try:

            file_path.relative_to(
                directory
            )

        except ValueError:

            continue

        indexed_by_path[
            str(file_path)
        ] = file_info

    # ------------------------------------------------------
    # Scan filesystem
    # ------------------------------------------------------

    current_files = scan_directory(
        str(directory)
    )

    result = {
        "directory": str(directory),
        "checked": 0,
        "unchanged": 0,
        "new": [],
        "modified": [],
        "missing": [],
    }

    current_paths = set()

    # ======================================================
    # CHECK CURRENT FILES
    # ======================================================

    for current_file in current_files:

        current_file_path = current_file.get(
            "path"
        )

        if not current_file_path:
            continue

        # --------------------------------------------------
        # IMPORTANT:
        # Ignore excluded paths
        # --------------------------------------------------

        if is_excluded_path(
            current_file_path
        ):
            continue

        file_path = str(
            Path(
                current_file_path
            ).absolute()
        )

        current_paths.add(
            file_path
        )

        # --------------------------------------------------
        # Find database record
        # --------------------------------------------------

        stored_file = indexed_by_path.get(
            file_path
        )

        # ==================================================
        # NEW FILE
        # ==================================================

        if stored_file is None:

            result["new"].append(
                current_file
            )

            continue

        result["checked"] += 1

        # ==================================================
        # MODIFIED / UNCHANGED
        # ==================================================

        try:

            current_state = get_file_state(
                file_path
            )

            if file_changed(
                stored_file,
                current_state,
            ):

                result["modified"].append(
                    {
                        "path": file_path,

                        "old_size": stored_file.get(
                            "size"
                        ),

                        "new_size": current_state.get(
                            "size"
                        ),

                        "old_modified_at": stored_file.get(
                            "modified_at"
                        ),

                        "new_modified_at": current_state.get(
                            "modified_at"
                        ),
                    }
                )

            else:

                result["unchanged"] += 1

        except (
            OSError,
            PermissionError,
        ):

            result["missing"].append(
                file_path
            )

    # ======================================================
    # FIND MISSING FILES
    # ======================================================

    for indexed_path in indexed_by_path:

        # --------------------------------------------------
        # Ignore excluded paths
        # --------------------------------------------------

        if is_excluded_path(
            indexed_path
        ):
            continue

        if indexed_path not in current_paths:

            result["missing"].append(
                indexed_path
            )

    return result


# ==========================================================
# APPLY FULL SYNCHRONIZATION
# ==========================================================

def apply_file_sync(
    directory_path: str,
) -> dict:
    """
    Perform complete filesystem synchronization.

    NEW FILE
        ↓
    SQLite INSERT
        ↓
    RAG INDEX

    MODIFIED FILE
        ↓
    SQLite UPDATE
        ↓
    RAG REMOVE OLD CHUNKS
        ↓
    RAG INDEX NEW CHUNKS

    MISSING FILE
        ↓
    SQLite DELETE
        ↓
    RAG REMOVE CHUNKS

    UNCHANGED
        ↓
    NOTHING
    """

    result = sync_file_index(
        directory_path
    )

    sync_result = {
        "directory": result["directory"],

        # --------------------------------------------------
        # SQLite
        # --------------------------------------------------

        "new_inserted": 0,
        "modified_updated": 0,
        "missing_removed": 0,

        # --------------------------------------------------
        # RAG
        # --------------------------------------------------

        "rag_new_indexed": 0,
        "rag_modified_updated": 0,
        "rag_removed": 0,

        # --------------------------------------------------
        # Other
        # --------------------------------------------------

        "unchanged": result["unchanged"],

        "errors": [],
    }

    # ======================================================
    # 1. NEW FILES
    # ======================================================

    for file_info in result["new"]:

        file_path = file_info.get(
            "path"
        )

        if not file_path:
            continue

        # Safety check
        if is_excluded_path(
            file_path
        ):
            continue

        # --------------------------------------------------
        # SQLite INSERT
        # --------------------------------------------------

        try:

            insert_file(
                file_info
            )

            sync_result[
                "new_inserted"
            ] += 1

        except Exception as e:

            sync_result["errors"].append(
                {
                    "operation": "sqlite_insert",
                    "path": file_path,
                    "error": str(e),
                }
            )

            # Do not index into RAG
            # if SQLite insertion failed.
            continue

        # --------------------------------------------------
        # RAG INDEX
        # --------------------------------------------------

        try:

            rag_result = rag_service.sync_file(
                file_path
            )

            status = rag_result.get(
                "status"
            )

            if status == "indexed":

                sync_result[
                    "rag_new_indexed"
                ] += 1

            elif status == "error":

                sync_result["errors"].append(
                    {
                        "operation": "rag_index",
                        "path": file_path,
                        "error": (
                            "RAG indexing failed."
                        ),
                    }
                )

        except Exception as e:

            sync_result["errors"].append(
                {
                    "operation": "rag_index",
                    "path": file_path,
                    "error": str(e),
                }
            )

    # ======================================================
    # 2. MODIFIED FILES
    # ======================================================

    for modified_file in result["modified"]:

        file_path = modified_file.get(
            "path"
        )

        if not file_path:
            continue

        # Safety check
        if is_excluded_path(
            file_path
        ):
            continue

        # --------------------------------------------------
        # SQLite UPDATE
        # --------------------------------------------------

        try:

            updated = update_file_metadata(
                file_path
            )

            if updated:

                sync_result[
                    "modified_updated"
                ] += 1

        except Exception as e:

            sync_result["errors"].append(
                {
                    "operation": "sqlite_update",
                    "path": file_path,
                    "error": str(e),
                }
            )

            continue

        # --------------------------------------------------
        # RAG UPDATE
        # --------------------------------------------------

        try:

            rag_result = rag_service.sync_file(
                file_path
            )

            status = rag_result.get(
                "status"
            )

            if status == "updated":

                sync_result[
                    "rag_modified_updated"
                ] += 1

            elif status == "indexed":

                # RAG did not previously contain
                # this document.
                sync_result[
                    "rag_new_indexed"
                ] += 1

            elif status == "error":

                sync_result["errors"].append(
                    {
                        "operation": "rag_update",
                        "path": file_path,
                        "error": (
                            "RAG re-indexing failed."
                        ),
                    }
                )

        except Exception as e:

            sync_result["errors"].append(
                {
                    "operation": "rag_update",
                    "path": file_path,
                    "error": str(e),
                }
            )

    # ======================================================
    # 3. MISSING FILES
    # ======================================================

    for file_path in result["missing"]:

        if not file_path:
            continue

        # Safety check
        if is_excluded_path(
            file_path
        ):
            continue

        # --------------------------------------------------
        # SQLite DELETE
        # --------------------------------------------------

        try:

            deleted = delete_file_record(
                file_path
            )

            if deleted:

                sync_result[
                    "missing_removed"
                ] += 1

        except Exception as e:

            sync_result["errors"].append(
                {
                    "operation": "sqlite_delete",
                    "path": file_path,
                    "error": str(e),
                }
            )

        # --------------------------------------------------
        # RAG REMOVE
        # --------------------------------------------------

        try:

            removed = rag_service.remove_document(
                file_path
            )

            if removed:

                sync_result[
                    "rag_removed"
                ] += 1

        except Exception as e:

            sync_result["errors"].append(
                {
                    "operation": "rag_remove",
                    "path": file_path,
                    "error": str(e),
                }
            )

    return sync_result