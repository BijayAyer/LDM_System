"""
tools.py

Strands tools for the Local Directory Management System.
"""

import os

from strands import tool

from backend.services.file_service import (
    scan_directory,
    count_files,
    search_file_by_name,
    search_files_by_extension,
    search_folder_by_name,
    search_exact_file,
    delete_file,
    rename_file,
    move_file,
    copy_file,
    create_folder,
    delete_folder,
    open_file,
    open_folder,
    find_duplicates,
    read_pdf,
    read_docx,
    read_text_file,
)

from backend.services.database_service import (
    get_all_files,
    index_folder,
)

from backend.rag.rag_service import (
    rag_service,
)

from backend.services.sync_service import (
    apply_file_sync,
)


# ==========================================================
# SCAN DIRECTORY
# ==========================================================

@tool
def scan_directory_tool(directory_path: str):
    try:
        files = scan_directory(directory_path)

        return {
            "success": True,
            "directory": directory_path,
            "count": len(files),
            "files": files,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# COUNT FILES
# ==========================================================

@tool
def count_files_tool(directory_path: str):
    """
    Count the total number of files in a directory.

    Args:
        directory_path: The directory to count files in.

    Returns:
        A dict with success status and file count.
    """
    try:
        result = count_files(directory_path)

        return {
            "success": True,
            "directory": directory_path,
            "count": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# INDEX DIRECTORY
# ==========================================================

@tool
def index_directory_tool(directory_path: str):
    """
    Scan a directory and bring it fully up to date in both
    SQLite and the RAG vector store: new files are inserted and
    embedded, modified files are re-embedded, and missing files
    are removed. Equivalent to sync_directory_tool.
    """
    try:
        result = index_folder(directory_path)

        return {
            "success": True,
            "directory": directory_path,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# SEARCH FILE BY NAME
# ==========================================================

@tool
def search_files_by_name_tool(filename: str):
    try:
        rows = search_file_by_name(filename)

        return {
            "success": True,
            "count": len(rows),
            "files": [dict(row) for row in rows],
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# SEARCH FILES BY EXTENSION
# ==========================================================

@tool
def search_files_by_extension_tool(extension: str):
    try:
        rows = search_files_by_extension(extension)

        return {
            "success": True,
            "count": len(rows),
            "files": [dict(row) for row in rows],
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# SEARCH FOLDER BY NAME
# ==========================================================

@tool
def search_folders_by_name_tool(folder_name: str):
    try:
        row = search_folder_by_name(folder_name)

        if row is None:
            return {
                "success": True,
                "found": False,
                "folder": None,
            }

        return {
            "success": True,
            "found": True,
            "folder": dict(row),
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# SEARCH EXACT FILE
# ==========================================================

@tool
def search_exact_file_tool(filename: str):
    try:
        row = search_exact_file(filename)

        if row is None:
            return {
                "success": True,
                "found": False,
                "file": None,
            }

        return {
            "success": True,
            "found": True,
            "file": dict(row),
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# OPEN FILE
# ==========================================================

@tool
def open_file_tool(file_path: str):
    try:
        result = open_file(file_path)

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# OPEN FOLDER
# ==========================================================

@tool
def open_folder_tool(folder_path: str):
    try:
        result = open_folder(folder_path)

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# DELETE FILE
# ==========================================================

@tool
def delete_file_tool(file_path: str):
    try:
        result = delete_file(file_path)

        # delete_file returns error message strings on failure
        if isinstance(result, str) and (
            result.startswith("File not found") or result.startswith("Failed to delete")
        ):
            return {
                "success": False,
                "error": result,
            }

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# RENAME FILE
# ==========================================================

@tool
def rename_file_tool(old_path: str, new_name: str):
    try:
        result = rename_file(old_path, new_name)

        if isinstance(result, str) and (
            result.startswith("File not found") or result.startswith("Failed to rename") or result.startswith("Permission") or result.startswith("File already")
        ):
            return {
                "success": False,
                "error": result,
            }

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# MOVE FILE
# ==========================================================

@tool
def move_file_tool(
    source_path: str,
    destination_folder: str,
):
    try:
        result = move_file(
            source_path,
            destination_folder,
        )

        # file_service returns error strings on failure (not None)
        if isinstance(result, str) and (
            result.startswith("Source file") or result.startswith("Destination") or result.startswith("Permission") or result.startswith("Failed to") or result.startswith("File already")
        ):
            return {
                "success": False,
                "error": result,
            }

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# COPY FILE
# ==========================================================

@tool
def copy_file_tool(
    source_path: str,
    destination_folder: str,
):
    try:
        result = copy_file(
            source_path,
            destination_folder,
        )

        # file_service returns error strings on failure (not None)
        if isinstance(result, str) and (
            result.startswith("Source file") or result.startswith("Destination") or result.startswith("Permission") or result.startswith("Failed to") or result.startswith("File already")
        ):
            return {
                "success": False,
                "error": result,
            }

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# CREATE FOLDER
# ==========================================================

@tool
def create_folder_tool(
    parent_path: str,
    folder_name: str,
):
    try:
        result = create_folder(
            parent_path,
            folder_name,
        )

        if result is None:
            return {
                "success": False,
                "error": (
                    "Parent folder does not exist "
                    "or folder already exists."
                ),
            }

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# DELETE FOLDER
# ==========================================================

@tool
def delete_folder_tool(folder_path: str):
    try:
        result = delete_folder(folder_path)

        if result is None:
            return {
                "success": False,
                "error": "Folder does not exist.",
            }

        if result is False:
            return {
                "success": False,
                "error": (
                    "Folder is not empty or "
                    "could not be deleted."
                ),
            }

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# READ PDF
# ==========================================================

@tool
def read_pdf_tool(file_path: str):
    try:
        text = read_pdf(file_path)

        return {
            "success": True,
            "file_path": file_path,
            "text": text,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# READ DOCX
# ==========================================================

@tool
def read_docx_tool(file_path: str):
    try:
        text = read_docx(file_path)

        return {
            "success": True,
            "file_path": file_path,
            "text": text,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# READ TXT / MD
# ==========================================================

@tool
def read_text_file_tool(file_path: str):
    try:
        text = read_text_file(file_path)

        return {
            "success": True,
            "file_path": file_path,
            "text": text,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# SEMANTIC SEARCH
# ==========================================================

@tool
def semantic_search_tool(
    query: str,
    filename: str | None = None,
    top_k: int = 5,
):
    try:
        file_path = None

        # Resolve filename through database.
        if filename:
            row = search_exact_file(filename)

            if row is None:
                return {
                    "success": True,
                    "found": False,
                    "results": [],
                    "message": (
                        f"No indexed file found named "
                        f"'{filename}'."
                    ),
                }

            file_path = row["path"]

        results = rag_service.search(
            query=query,
            top_k=top_k,
            file_path=file_path,
        )

        sources = []

        for result in results:
            metadata = result.get(
                "metadata",
                {},
            )

            source = metadata.get(
                "file_path"
            )

            if source and source not in sources:
                sources.append(source)

        return {
            "success": True,
            "query": query,
            "count": len(results),
            "results": results,
            "sources": sources,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# INDEX DOCUMENTS FOR RAG
# ==========================================================

@tool
def index_documents_for_rag_tool(
    limit: int | None = None,
):
    try:
        result = rag_service.index_supported_files(
            limit=limit
        )

        return {
            "success": True,
            **result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# SYNC ONE FILE TO RAG
# ==========================================================

@tool
def sync_file_to_rag_tool(file_path: str):
    try:
        result = rag_service.sync_file(
            file_path
        )

        return {
            "success": True,
            "file_path": file_path,
            **result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# FIND DUPLICATE FILES
# ==========================================================

def _serialize_duplicate_groups(all_duplicate_groups):
    """
    Convert raw duplicate groups (lists of raw file dicts) into
    the serialized dict format shared by the agent tool and the
    REST API.
    """

    groups = []

    for index, group in enumerate(
        all_duplicate_groups,
        start=1,
    ):
        files_in_group = []

        for file_info in group:
            files_in_group.append(
                {
                    "name": file_info.get("name"),
                    "path": file_info.get("path"),
                    "size": file_info.get("size"),
                    "extension": file_info.get("extension"),
                    "parent": file_info.get("parent"),
                    "created_at": file_info.get("created_at"),
                    "modified_at": file_info.get("modified_at"),
                }
            )

        groups.append(
            {
                "group_number": index,
                "duplicate_count": len(
                    files_in_group
                ),
                "files": files_in_group,
            }
        )

    return groups


def get_all_duplicate_groups():
    """
    Plain (non-agent) helper that returns EVERY duplicate group
    found in the indexed database, fully serialized and NOT
    truncated.

    Use this from the REST API / dashboard, where pagination
    should be handled by the caller. Do not expose this directly
    to the LLM agent -- it can be arbitrarily large and would
    blow up the chat context. The agent should keep using
    find_duplicate_files_tool() below, which stays capped at 10.
    """

    rows = get_all_files()

    files = [
        dict(row)
        for row in rows
    ]

    all_duplicate_groups = find_duplicates(
        files
    )

    return _serialize_duplicate_groups(
        all_duplicate_groups
    )


@tool
def find_duplicate_files_tool():
    """
    Find duplicate files in the indexed database.

    The database may contain many duplicate groups,
    but this tool returns only the first 10. This cap is
    intentional: this function's output is fed into the LLM's
    context window, so it must stay small. For the full,
    paginated list (e.g. for the dashboard/duplicates page),
    use get_all_duplicate_groups() instead.
    """

    try:
        groups = get_all_duplicate_groups()

        limited_groups = groups[:10]

        return {
            "success": True,
            "total_duplicate_groups_found": len(
                groups
            ),
            "returned_duplicate_groups": len(
                limited_groups
            ),
            "duplicate_groups": limited_groups,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# DELETE DUPLICATE FILES
# ==========================================================

@tool
def delete_duplicate_files_tool(
    file_paths: list[str],
):
    from backend.services.file_service import delete_file as svc_delete_file
    from backend.rag.rag_service import rag_service as _rag

    deleted = []
    failed = []

    for file_path in file_paths:

        if not file_path:
            continue

        file_path = os.path.abspath(file_path)

        if not os.path.isfile(file_path):
            failed.append(
                {
                    "path": file_path,
                    "error": "File does not exist.",
                }
            )
            continue

        result = svc_delete_file(file_path)

        # svc_delete_file returns an error string on failure
        if isinstance(result, str) and (
            result.startswith("File not found")
            or result.startswith("Failed to")
            or result.startswith("Permission")
        ):
            failed.append(
                {
                    "path": file_path,
                    "error": result,
                }
            )
            continue

        # Remove from RAG vector store as well
        try:
            _rag.remove_document(file_path)
        except Exception:
            pass

        deleted.append(file_path)

    return {
        "success": len(failed) == 0,
        "deleted": deleted,
        "failed": failed,
        "deleted_count": len(deleted),
        "failed_count": len(failed),
    }


# ==========================================================
# SYNC DIRECTORY
# ==========================================================

@tool
def sync_directory_tool(
    directory_path: str,
):
    """
    Synchronize filesystem, SQLite and RAG.
    """

    try:
        result = apply_file_sync(
            directory_path
        )

        return {
            "success": True,
            **result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }