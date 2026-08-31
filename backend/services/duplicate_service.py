import hashlib
import os

from backend.services.database_service import get_all_files


def calculate_file_hash(file_path: str) -> str:
    """
    Calculate SHA-256 hash of a file.
    """

    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:
        while chunk := file.read(1024 * 1024):
            sha256.update(chunk)

    return sha256.hexdigest()


def find_duplicates(files: list[dict]) -> list[list[dict]]:
    """
    Find files with identical content.

    Uses file size as a cheap first filter,
    then SHA-256 for files with matching sizes.

    Returns:
        A list of duplicate groups.
    """

    # ---------------------------------------------------------
    # STEP 1: Group files by file size
    # ---------------------------------------------------------

    size_groups: dict[int, list[dict]] = {}

    for file_info in files:

        file_path = file_info["path"]

        # Skip files that no longer exist
        if not os.path.isfile(file_path):
            continue

        try:
            file_size = os.path.getsize(file_path)

            size_groups.setdefault(
                file_size,
                []
            ).append(file_info)

        except (PermissionError, OSError) as e:
            print(
                f"Could not inspect {file_path}: {e}"
            )

    # ---------------------------------------------------------
    # STEP 2: Hash only files with matching sizes
    # ---------------------------------------------------------

    hash_groups: dict[str, list[dict]] = {}

    for group in size_groups.values():

        # If only one file has this size,
        # it cannot have a duplicate.
        if len(group) < 2:
            continue

        for file_info in group:

            file_path = file_info["path"]

            try:
                file_hash = calculate_file_hash(
                    file_path
                )

                hash_groups.setdefault(
                    file_hash,
                    []
                ).append(file_info)

            except (PermissionError, OSError) as e:
                print(
                    f"Could not hash {file_path}: {e}"
                )

    # ---------------------------------------------------------
    # STEP 3: Keep only groups containing duplicates
    # ---------------------------------------------------------

    duplicates = [
        group
        for group in hash_groups.values()
        if len(group) > 1
    ]

    return duplicates


def find_indexed_duplicates() -> list[list[dict]]:
    """
    Find duplicate files using files already indexed
    in the SQLite database.

    Returns:
        A list of duplicate groups.
    """

    files = get_all_files()

    return find_duplicates(files)


def delete_duplicate_files(
    file_paths: list[str],
) -> dict:
    """
    Permanently delete selected duplicate files.

    This function only deletes files explicitly supplied
    by the user.

    Returns:
        {
            "deleted": [...],
            "failed": [...],
        }
    """

    deleted = []
    failed = []

    for file_path in file_paths:

        if not file_path:
            continue

        file_path = os.path.abspath(file_path)

        # -------------------------------------------------
        # Safety check
        # -------------------------------------------------

        if not os.path.isfile(file_path):
            failed.append(
                {
                    "path": file_path,
                    "error": "File does not exist.",
                }
            )
            continue

        try:

            os.remove(file_path)

            deleted.append(file_path)

        except (
            PermissionError,
            OSError,
        ) as e:

            failed.append(
                {
                    "path": file_path,
                    "error": str(e),
                }
            )

    return {
        "deleted": deleted,
        "failed": failed,
    }