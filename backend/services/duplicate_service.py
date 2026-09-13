"""
duplicate_service.py
--------------------
Delegates duplicate file detection and management to backend.services.file_service.
Maintained for backwards compatibility.
"""

from backend.services.file_service import (
    calculate_file_hash,
    find_duplicates,
    find_indexed_duplicates,
    delete_duplicate_files,
)

__all__ = [
    "calculate_file_hash",
    "find_duplicates",
    "find_indexed_duplicates",
    "delete_duplicate_files",
]