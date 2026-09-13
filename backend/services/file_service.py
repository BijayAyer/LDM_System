"""
file_service.py
---------------
Handles file and folder operations.

Responsibilities:
- Scan directories
- Count files
- Open files/folders
- Delete files
- Rename files
- Move files
- Copy files
- Create/delete folders
- Read PDF files
- Read DOCX files
- Read text/Markdown files
- Search files/folders
- Find duplicate files from supplied file data
"""

import hashlib
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from backend.database.database import get_connection
from backend.utils import get_logger

logger = get_logger(__name__)
from backend.utils import EXCLUDED_DIRECTORIES, EXCLUDED_FILES, get_logger
from pypdf import PdfReader
from docx import Document

logger = get_logger(__name__)


# ==========================================================
# PATH VALIDATION
# ==========================================================

def _validate_file_path(file_path: str) -> None:
    """
    Validate that a file path is safe and doesn't use path traversal.

    Raises ValueError if the path is invalid.
    """
    if not file_path:
        raise ValueError("File path cannot be empty")

    # Reject paths with path traversal attempts
    if ".." in file_path or file_path.startswith("/.."):
        raise ValueError("Path traversal detected in file path")

    # Normalize and resolve the path
    resolved = Path(file_path).resolve()

    # Ensure the path exists
    if not resolved.exists():
        raise ValueError(f"Path does not exist: {file_path}")


# ==========================================================
# DOCUMENT READING ERRORS
# ==========================================================

class DocumentReadError(Exception):
    """
    Raised when a document cannot be read.

    The read_* helpers used to RETURN the string
    "Failed to read PDF: ..." on failure. Because that is
    non-empty text, the RAG indexer happily chunked, embedded
    and stored the error message as if it were document content,
    poisoning the vector store with chunks that match nothing
    useful. Raising keeps failures out of the index -- the agent
    tools already wrap these calls in try/except.
    """


# ==========================================================
# EXTRACTED TEXT NORMALISATION
# ==========================================================

_MULTI_BLANK_LINES = re.compile(r"\n{3,}")
_TRAILING_SPACES = re.compile(r"[ \t]+\n")


def _looks_character_spaced(line: str) -> bool:
    """
    Detect the "L a n g u a g e s :  E n g l i s h" pattern.

    Some PDFs (especially designer-made ones with custom kerning)
    make pypdf emit a space after every glyph. Embedded as-is,
    almost no query ever matches those chunks -- which is why
    searches over such documents came back empty.
    """

    tokens = line.split(" ")

    # Ignore the padding produced by word gaps ("  " -> "").
    tokens = [token for token in tokens if token]

    if len(tokens) < 6:
        return False

    singles = sum(1 for token in tokens if len(token) == 1)

    return singles / len(tokens) >= 0.7


def _unspace_line(line: str) -> str:
    """
    Rebuild a character-spaced line.

    Runs of 2+ spaces are real word gaps; single spaces are the
    per-glyph padding and get removed.
    """

    words = re.split(r" {2,}", line)

    return " ".join(
        word.replace(" ", "")
        for word in words
        if word.strip()
    ).strip()


def normalize_extracted_text(text: str) -> str:
    """
    Clean up text pulled out of a PDF/DOCX before chunking.
    """

    if not text:
        return ""

    # Normalise line endings and strip the PDF soft-hyphen and
    # zero-width characters that break word matching.
    text = (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("­", "")
        .replace("​", "")
        .replace("﻿", "")
    )

    lines = []

    for line in text.split("\n"):

        if _looks_character_spaced(line):
            line = _unspace_line(line)

        lines.append(line.rstrip())

    text = "\n".join(lines)

    text = _TRAILING_SPACES.sub("\n", text)
    text = _MULTI_BLANK_LINES.sub("\n\n", text)

    return text.strip()


# ==========================================================
# SCANNER CONFIGURATION
# ==========================================================
# NOTE: EXCLUDED_DIRECTORIES and EXCLUDED_FILES are now imported
# from backend.utils.config to maintain a single source of truth.
# See backend/utils/config.py


# ==========================================================
# SCAN DIRECTORY
# ==========================================================

def scan_directory(directory_path: str) -> list[dict]:
    """
    Scan a directory recursively and return information
    about relevant files.

    Excluded directories and system files are skipped.
    """

    files = []

    if not os.path.isdir(directory_path):
        raise FileNotFoundError(
            f"Directory does not exist: {directory_path}"
        )

    for root, dirs, filenames in os.walk(
        directory_path,
        topdown=True
    ):

        # Prevent os.walk from entering excluded directories.
        dirs[:] = [
            directory
            for directory in dirs
            if directory not in EXCLUDED_DIRECTORIES
        ]

        for filename in filenames:

            if filename in EXCLUDED_FILES:
                continue

            full_path = os.path.join(root, filename)
            path = Path(full_path)

            try:
                stat = path.stat()

                files.append({
                    "name": path.name,
                    "extension": path.suffix,
                    "path": str(path),
                    "parent": str(path.parent),
                    "size": stat.st_size,
                    "created_at": stat.st_ctime,
                    "modified_at": stat.st_mtime,
                })

            except (
                PermissionError,
                FileNotFoundError,
                OSError
            ) as e:

                logger.warning(
                    f"Could not inspect {full_path}: {e}"
                )

    return files


# ==========================================================
# COUNT FILES
# ==========================================================

def count_files(directory_path: str) -> int:
    """
    Return total number of relevant files.
    """

    return len(scan_directory(directory_path))


# ==========================================================
# OPEN FILE
# ==========================================================

def _is_headless_environment() -> bool:
    """Detect if running in a container or headless server without a desktop GUI."""
    if os.getenv("IS_CONTAINER", "").lower() in ("true", "1") or os.getenv("HEADLESS", "").lower() in ("true", "1"):
        return True
    system = platform.system()
    if system == "Linux" and not os.getenv("DISPLAY") and not os.getenv("WAYLAND_DISPLAY"):
        return True
    return False


def open_file(file_path: str):
    """
    Open a file using the operating system's default application.
    Gracefully handles headless/container environments.
    """
    if _is_headless_environment():
        return "Operating system GUI not available (running in headless/container environment)."

    system = platform.system()

    try:
        if system == "Darwin":
            subprocess.run(["open", file_path], check=True)
        elif system == "Windows":
            subprocess.run(["start", "", file_path], shell=True, check=True)
        elif system == "Linux":
            subprocess.run(["xdg-open", file_path], check=True)
        else:
            return "Unsupported operating system."

        return f"Opened:\n{file_path}"
    except subprocess.CalledProcessError as e:
        return f"Could not launch default application for file: {e}"
    except Exception as e:
        return f"Failed to open file: {e}"


# ==========================================================
# OPEN FOLDER
# ==========================================================

def open_folder(folder_path: str):
    """
    Open a folder using the operating system's file explorer.
    Gracefully handles headless/container environments.
    """
    if _is_headless_environment():
        return "Operating system GUI not available (running in headless/container environment)."

    system = platform.system()

    try:
        if system == "Darwin":
            subprocess.run(["open", folder_path], check=True)
        elif system == "Windows":
            subprocess.run(["explorer", folder_path], check=True)
        elif system == "Linux":
            subprocess.run(["xdg-open", folder_path], check=True)
        else:
            return "Unsupported operating system."

        return f"Opened folder:\n{folder_path}"
    except subprocess.CalledProcessError as e:
        return f"Could not open directory in file explorer: {e}"
    except Exception as e:
        return f"Failed to open folder: {e}"



# ==========================================================
# DELETE FILE
# ==========================================================

def delete_file(file_path: str):
    """
    Delete a file from disk, database, and vector store.
    """
    # Safety: enforce containment before any deletion
    try:
        from backend.security.validation import validate_file_path
        validate_file_path(file_path)
    except Exception as e:
        return f"Access denied: {e}"

    if not os.path.exists(file_path):
        return f"File not found: {file_path}"

    connection = None
    try:
        # Delete file from filesystem first
        os.remove(file_path)

        # File deletion succeeded, now clean up DB record
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM files WHERE path = ?",
            (file_path,),
        )
        connection.commit()

        # Clean up vector store if present
        try:
            from backend.rag.vector_store import VectorStore
            vs = VectorStore()
            vs.remove_file(file_path)
        except Exception:
            pass

        return f"Deleted:\n{file_path}"

    except PermissionError:
        return f"Permission denied: cannot delete {file_path}"
    except Exception as e:
        return f"Failed to delete file: {e}"
    finally:
        if connection is not None:
            connection.close()


# ==========================================================
# RENAME FILE
# ==========================================================

def rename_file(
    old_path: str,
    new_name: str
):
    """
    Rename a file.
    """

    if not os.path.exists(old_path):
        return "File not found."

    folder = os.path.dirname(old_path)
    new_path = os.path.join(folder, new_name)

    try:
        os.rename(old_path, new_path)

        return {
            "old_path": old_path,
            "new_path": new_path,
            "new_name": new_name,
        }
    except PermissionError:
        return f"Permission denied: cannot rename {old_path}"
    except FileExistsError:
        return f"File already exists: {new_path}"
    except Exception as e:
        return f"Failed to rename file: {e}"


# ==========================================================
# MOVE FILE
# ==========================================================

def move_file(
    source_path: str,
    destination_folder: str
):
    """
    Move a file to another folder.
    """

    if not os.path.exists(source_path):
        return "Source file not found."

    if not os.path.isdir(destination_folder):
        return "Destination folder does not exist."

    filename = os.path.basename(source_path)
    new_path = os.path.join(
        destination_folder,
        filename
    )

    try:
        shutil.move(source_path, new_path)

        return {
            "old_path": source_path,
            "new_path": new_path,
            "filename": filename,
        }
    except PermissionError:
        return f"Permission denied: cannot move {source_path}"
    except FileExistsError:
        return f"File already exists at destination: {new_path}"
    except Exception as e:
        return f"Failed to move file: {e}"


# ==========================================================
# COPY FILE
# ==========================================================

def copy_file(
    source_path: str,
    destination_folder: str
):
    """
    Copy a file to another folder.
    """

    if not os.path.isfile(source_path):
        return "Source file not found."

    if not os.path.isdir(destination_folder):
        return "Destination folder does not exist."

    filename = os.path.basename(source_path)
    new_path = os.path.join(
        destination_folder,
        filename
    )

    try:
        shutil.copy2(source_path, new_path)

        return {
            "source_path": source_path,
            "new_path": new_path,
            "filename": filename,
        }
    except PermissionError:
        return f"Permission denied: cannot copy {source_path}"
    except FileExistsError:
        return f"File already exists at destination: {new_path}"
    except Exception as e:
        return f"Failed to copy file: {e}"


# ==========================================================
# CREATE FOLDER
# ==========================================================

def create_folder(
    parent_path: str,
    folder_name: str
):
    """
    Create a new folder inside the given parent directory.
    """

    if not os.path.isdir(parent_path):
        return None

    new_path = os.path.join(
        parent_path,
        folder_name
    )

    if os.path.exists(new_path):
        return None

    os.makedirs(new_path)

    return {
        "name": folder_name,
        "path": new_path,
        "parent": parent_path,
    }


# ==========================================================
# DELETE FOLDER
# ==========================================================

def delete_folder(folder_path: str):
    """
    Delete an empty folder.
    """

    if not os.path.isdir(folder_path):
        return None

    try:

        os.rmdir(folder_path)

        return folder_path

    except OSError:

        return False


# ==========================================================
# READ PDF
# ==========================================================

def read_pdf(file_path: str) -> str:
    """
    Extract text from a PDF file.

    Strategy, best extractor first:

    1. PyMuPDF -- keeps word spacing intact on PDFs where pypdf
       emits a space after every glyph, so the resulting chunks
       actually embed and retrieve.
    2. pypdf -- fallback when PyMuPDF isn't installed or returns
       nothing.
    3. OCR (PyMuPDF rasterise + pytesseract) -- for scanned or
       image-only PDFs that have no text layer at all.

    Raises DocumentReadError if the file cannot be read at all.
    """

    errors: list[str] = []

    extracted = ""

    # -----------------------------------------------------
    # 1. PyMuPDF
    # -----------------------------------------------------

    try:
        extracted = _read_pdf_pymupdf(file_path)

    except Exception as error:
        errors.append(f"pymupdf: {error}")

    # -----------------------------------------------------
    # 2. pypdf
    # -----------------------------------------------------

    if len(extracted.strip()) < 20:

        try:
            fallback = _read_pdf_pypdf(file_path)

            if len(fallback.strip()) > len(extracted.strip()):
                extracted = fallback

        except Exception as error:
            errors.append(f"pypdf: {error}")

    # -----------------------------------------------------
    # 3. OCR
    # -----------------------------------------------------

    if len(extracted.strip()) < 20:

        ocr_text = _ocr_pdf(file_path)

        if ocr_text.strip():
            extracted = ocr_text

    if not extracted.strip() and errors:
        raise DocumentReadError(
            f"Failed to read PDF '{file_path}': "
            f"{'; '.join(errors)}"
        )

    return normalize_extracted_text(extracted)


def _read_pdf_pymupdf(file_path: str) -> str:
    """Extract embedded text with PyMuPDF, if available."""

    try:
        import fitz  # PyMuPDF
    except ImportError:
        return ""

    pages = []

    document = fitz.open(file_path)

    try:
        for page in document:

            text = page.get_text("text")

            if text and text.strip():
                pages.append(text)

    finally:
        document.close()

    return "\n\n".join(pages)


def _read_pdf_pypdf(file_path: str) -> str:
    """Extract embedded text with pypdf."""

    reader = PdfReader(file_path)

    pages = []

    for page in reader.pages:

        try:
            text = page.extract_text()
        except Exception:
            continue

        if text and text.strip():
            pages.append(text)

    return "\n\n".join(pages)


def _ocr_pdf(file_path: str) -> str:
    """
    OCR fallback for scanned PDFs using PyMuPDF (page
    rasterization) + pytesseract (text recognition).

    Requires the Tesseract OCR engine to be installed on the
    system (e.g. `brew install tesseract` on macOS) plus the
    `pymupdf` and `pytesseract` Python packages. Returns an
    empty string if OCR isn't available or fails, so callers
    can fall back gracefully instead of crashing.
    """

    try:
        import fitz  # PyMuPDF
        import pytesseract
        from PIL import Image
    except ImportError:
        return ""

    text_parts = []

    try:
        doc = fitz.open(file_path)

        for page in doc:
            pixmap = page.get_pixmap(dpi=300)
            image = Image.frombytes(
                "RGB",
                [pixmap.width, pixmap.height],
                pixmap.samples,
            )
            page_text = pytesseract.image_to_string(image)

            if page_text.strip():
                text_parts.append(page_text)

        doc.close()

    except Exception:
        return ""

    return "\n\n".join(text_parts)


# ==========================================================
# READ DOCX
# ==========================================================

def read_docx(file_path: str) -> str:
    """
    Extract text from a DOCX file, including table cells.

    Raises DocumentReadError instead of returning the error text
    as if it were document content.
    """

    try:

        document = Document(file_path)

        parts = []

        for paragraph in document.paragraphs:

            if paragraph.text.strip():
                parts.append(paragraph.text)

        # Tables carry a lot of the real content in CVs,
        # invoices and reports; skipping them meant those
        # documents indexed as nearly empty.
        for table in document.tables:

            for row in table.rows:

                cells = [
                    cell.text.strip()
                    for cell in row.cells
                    if cell.text.strip()
                ]

                if cells:
                    parts.append(" | ".join(cells))

        return normalize_extracted_text("\n\n".join(parts))

    except Exception as e:

        raise DocumentReadError(
            f"Failed to read DOCX '{file_path}': {e}"
        ) from e


# ==========================================================
# READ TEXT / MARKDOWN
# ==========================================================

def read_text_file(file_path: str) -> str:
    """
    Read a plain text or Markdown file.

    Raises DocumentReadError instead of returning the error text
    as if it were document content.
    """

    try:

        with open(
            file_path,
            "r",
            encoding="utf-8",
            errors="ignore",
        ) as file:

            return file.read()

    except Exception as e:

        raise DocumentReadError(
            f"Failed to read text file '{file_path}': {e}"
        ) from e


# ==========================================================
# SEARCH FILE BY NAME
# ==========================================================

def search_file_by_name(
    filename: str
):
    """
    Search files by partial filename.
    """

    connection = get_connection()
    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM files
            WHERE LOWER(name) LIKE LOWER(?)
            LIMIT 10
            """,
            (f"%{filename}%",)
        )

        rows = cursor.fetchall()
        return rows

    finally:
        connection.close()


# ==========================================================
# SEARCH FILES BY EXTENSION
# ==========================================================

def search_files_by_extension(
    extension: str
):
    """
    Search files by extension.
    """

    connection = get_connection()
    try:
        cursor = connection.cursor()

        if not extension.startswith("."):
            extension = "." + extension

        cursor.execute(
            """
            SELECT *
            FROM files
            WHERE LOWER(extension) = LOWER(?)
            LIMIT 50
            """,
            (extension,)
        )

        rows = cursor.fetchall()
        return rows

    finally:
        connection.close()


# ==========================================================
# SEARCH FOLDER BY NAME
# ==========================================================

def search_folder_by_name(
    folder_name: str
):
    """
    Search for a folder by partial name.
    """

    connection = get_connection()
    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT path
            FROM folders
            WHERE LOWER(name) LIKE LOWER(?)
            LIMIT 1
            """,
            (f"%{folder_name}%",)
        )

        row = cursor.fetchone()
        return row

    finally:
        connection.close()


# ==========================================================
# SEARCH EXACT FILE
# ==========================================================

def search_exact_file(
    filename: str
):
    """
    Search for a file using an exact filename.
    """

    connection = get_connection()
    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT path
            FROM files
            WHERE LOWER(name) = LOWER(?)
            LIMIT 1
            """,
            (filename,)
        )

        row = cursor.fetchone()
        return row

    finally:
        connection.close()


# ==========================================================
# CALCULATE FILE HASH
# ==========================================================

def calculate_file_hash(
    file_path: str
) -> str:
    """
    Calculate SHA-256 hash of a file.
    """

    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:

        while chunk := file.read(1024 * 1024):

            sha256.update(chunk)

    return sha256.hexdigest()


# ==========================================================
# FIND DUPLICATES
# ==========================================================

def find_duplicates(
    files: list[dict]
) -> list[list[dict]]:
    """
    Find files with identical content.

    Uses file size as a cheap first filter,
    then SHA-256 for files with matching sizes.

    Returns:
        A list of duplicate groups.
    """

    # ------------------------------------------------------
    # STEP 1: Group files by size
    # ------------------------------------------------------

    size_groups: dict[
        int,
        list[dict]
    ] = {}

    for file_info in files:

        file_path = file_info["path"]

        if not os.path.isfile(file_path):
            continue

        try:

            file_size = os.path.getsize(
                file_path
            )

            size_groups.setdefault(
                file_size,
                []
            ).append(file_info)

        except (
            PermissionError,
            OSError
        ) as e:

            logger.warning(
                f"Could not inspect {file_path}: {e}"
            )

    # ------------------------------------------------------
    # STEP 2: Hash files with matching sizes
    # ------------------------------------------------------

    hash_groups: dict[
        str,
        list[dict]
    ] = {}

    for group in size_groups.values():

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

            except (
                PermissionError,
                OSError
            ) as e:

                logger.warning(
                    f"Could not hash {file_path}: {e}"
                )

    # ------------------------------------------------------
    # STEP 3: Keep only actual duplicate groups
    # ------------------------------------------------------

    duplicates = [
        group
        for group in hash_groups.values()
        if len(group) > 1
    ]

    return duplicates