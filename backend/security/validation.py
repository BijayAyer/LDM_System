"""Input validation utilities for LDM System."""

import os
from pathlib import Path
from typing import List, Optional
from fastapi import HTTPException, status

from backend.utils import get_logger

logger = get_logger(__name__)

# Max file size: 5GB
MAX_FILE_SIZE = 5 * 1024 * 1024 * 1024

# Max query length: 10KB
MAX_QUERY_LENGTH = 10 * 1024

# Allowed file extensions (optional whitelist)
ALLOWED_EXTENSIONS = {
    ".pdf", ".txt", ".md", ".docx", ".doc", ".xlsx", ".xls",
    ".pptx", ".ppt", ".json", ".csv", ".html", ".xml", ".py",
    ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".h",
}

# Dangerous path patterns to block (command injection and null byte attempts)
DANGEROUS_PATTERNS = {
    "..", "`", ";", "|", "&", "<", ">", "\0",
}


def get_allowed_roots() -> list[Path]:
    """Get resolved allowed root directories from environment or defaults."""
    raw = os.getenv("WATCH_DIRECTORIES", "~/Downloads,~/Documents,~/Desktop")
    roots = []
    for d in raw.split(","):
        d = d.strip()
        if d:
            roots.append(Path(os.path.expanduser(d)).resolve())
    return roots


def is_path_in_allowed_roots(path: Path, allowed_roots: Optional[list[Path]] = None) -> bool:
    """Check if resolved path is contained within any of the allowed root directories."""
    if allowed_roots is None:
        allowed_roots = get_allowed_roots()

    resolved = path.resolve()
    for root in allowed_roots:
        try:
            # Check if path is equal to or a subpath of root
            if resolved == root or resolved.is_relative_to(root):
                return True
        except (ValueError, AttributeError):
            pass
    return False


def validate_file_path(
    file_path: str,
    allow_nonexistent: bool = False,
    enforce_containment: bool = True,
) -> Path:
    """
    Validate, sanitize, and verify boundary containment for a file path.

    Args:
        file_path: Path to validate
        allow_nonexistent: If True, allow non-existent paths
        enforce_containment: If True, verify path is inside allowed root directories

    Returns:
        Validated and resolved Path object

    Raises:
        HTTPException: If path is invalid, dangerous, outside sandbox, or not found
    """
    if not file_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File path cannot be empty",
        )

    if len(file_path) > 4096:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File path is too long",
        )

    # Check for dangerous patterns
    for pattern in DANGEROUS_PATTERNS:
        if pattern in file_path:
            logger.warning(f"Dangerous pattern '{pattern}' in path: {file_path[:50]}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid characters in file path",
            )

    try:
        path = Path(file_path).resolve()
    except (ValueError, OSError) as e:
        logger.warning(f"Invalid file path: {file_path} - {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path",
        )

    # Enforce boundary containment to prevent arbitrary file reading/deletion
    if enforce_containment and not is_path_in_allowed_roots(path):
        logger.warning(f"Boundary violation attempt: {path} is outside allowed roots")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Path is outside watched directories",
        )

    if not allow_nonexistent and not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File or directory not found",
        )

    return path


def validate_folder_path(folder_path: str) -> Path:
    """
    Validate and normalize a folder path.

    Args:
        folder_path: Path to validate

    Returns:
        Validated Path object

    Raises:
        HTTPException: If path is invalid or dangerous
    """
    if not folder_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Folder path cannot be empty",
        )

    path = validate_file_path(folder_path, allow_nonexistent=False)

    if not path.is_dir():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path is not a directory",
        )

    return path


def validate_query(query: str, max_length: int = MAX_QUERY_LENGTH) -> str:
    """
    Validate search query.

    Args:
        query: Query string to validate
        max_length: Maximum query length

    Returns:
        Validated query

    Raises:
        HTTPException: If query is invalid
    """
    if not query or not query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query cannot be empty",
        )

    if len(query) > max_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Query too long (max {max_length} characters)",
        )

    return query.strip()


def validate_file_name(file_name: str) -> str:
    """
    Validate file name (sanitize).

    Args:
        file_name: File name to validate

    Returns:
        Validated file name

    Raises:
        HTTPException: If file name is invalid
    """
    if not file_name or not file_name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name cannot be empty",
        )

    file_name = file_name.strip()

    # Check for dangerous patterns
    for pattern in DANGEROUS_PATTERNS:
        if pattern in file_name:
            logger.warning(f"Dangerous pattern in file name: {file_name}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid characters in file name",
            )

    # Limit length
    if len(file_name) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name is too long (max 255 characters)",
        )

    return file_name


def validate_pagination(page: int = 1, page_size: int = 50) -> tuple[int, int]:
    """
    Validate pagination parameters.

    Args:
        page: Page number
        page_size: Items per page

    Returns:
        Validated (page, page_size) tuple

    Raises:
        HTTPException: If parameters are invalid
    """
    if page < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page must be >= 1",
        )

    if page_size < 1 or page_size > 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page size must be between 1 and 200",
        )

    return page, page_size


def validate_top_k(top_k: int = 5) -> int:
    """
    Validate top_k parameter for search.

    Args:
        top_k: Number of results to return

    Returns:
        Validated top_k

    Raises:
        HTTPException: If parameter is invalid
    """
    if top_k < 1 or top_k > 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="top_k must be between 1 and 20",
        )

    return top_k
