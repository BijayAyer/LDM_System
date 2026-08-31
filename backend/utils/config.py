"""
config.py
---------
Centralized configuration for LDM System.
"""

# ==========================================================
# SCANNER CONFIGURATION
# ==========================================================

# Directories that should NOT be scanned/indexed.
EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    ".cache",
    ".DS_Store",
    ".idea",
    ".pytest_cache",
    "build",
    "dist",
    "*.egg-info",
}

# Files that should NOT be scanned/indexed.
EXCLUDED_FILES = {
    ".DS_Store",
    ".localized",
    "Thumbs.db",
    ".gitkeep",
}

# ==========================================================
# RAG CONFIGURATION
# ==========================================================

# Default chunk size for document splitting
RAG_CHUNK_SIZE = 800

# Default overlap between chunks
RAG_CHUNK_OVERLAP = 100

# Default number of results to return
RAG_DEFAULT_TOP_K = 5

# Maximum number of results to return
RAG_MAX_TOP_K = 20

# ==========================================================
# WATCHER CONFIGURATION
# ==========================================================

# Default debounce time in seconds
WATCHER_DEFAULT_DEBOUNCE_SECONDS = 2.0

# ==========================================================
# API CONFIGURATION
# ==========================================================

# Maximum page size for paginated endpoints
MAX_PAGE_SIZE = 200

# Default page size
DEFAULT_PAGE_SIZE = 50

# ==========================================================
# FILE OPERATIONS
# ==========================================================

# Maximum file size to process (in bytes)
# Default: 500 MB
MAX_FILE_SIZE = 500 * 1024 * 1024

# Supported document extensions
SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".txt",
    ".md",
    ".markdown",
    ".rtf",
    ".jpg",
    ".jpeg",
    ".png",
}

# ==========================================================
# SECURITY
# ==========================================================

# Rate limiting (requests per minute, per IP)
RATE_LIMIT_PER_MINUTE = 60

# Maximum path length to prevent DoS
MAX_PATH_LENGTH = 4096
