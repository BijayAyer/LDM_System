import os
import re
import shutil
from contextlib import asynccontextmanager
from math import ceil
from threading import Thread
from collections import defaultdict
from time import time

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.utils import get_logger, DEFAULT_PAGE_SIZE, RATE_LIMIT_PER_MINUTE
from backend.agent.agent import ask_agent
from backend.agent.tools import (
    find_duplicate_files_tool,
    get_all_duplicate_groups,
)
from backend.security.auth import verify_api_key, optional_api_key
from backend.security.rate_limiting import limiter, rate_limit_exceeded_handler
from backend.security.validation import (
    validate_file_path,
    validate_folder_path,
    validate_query,
    validate_file_name,
    validate_pagination,
    validate_top_k,
)

from backend.database.schema import create_tables

from backend.services.database_service import (
    count_indexed_files,
    get_all_files,
    index_folder,
)
from backend.services.cache_service import (
    cache_get_or_compute,
    cache_clear,
)

from backend.services.file_service import (
    scan_directory,
    create_folder,
    delete_folder,
    open_folder,
    open_file,
    delete_file,
    search_exact_file,
)
from backend.services.watcher_service import start_file_watcher
from backend.services.sync_service import apply_file_sync

from backend.rag.rag_service import rag_service
from backend.rag.qa_service import answer_from_context
from backend.rag import qa_service as qa
from backend.rag.query_target import resolve_target_file
from backend.services.conversation_service import (
    get_history,
    append_turn,
    clear_history,
)

logger = get_logger(__name__)


# ==========================================================
# CONFIGURATION
# ==========================================================

load_dotenv()

# ==========================================================
# CONFIGURATION VALIDATION ON STARTUP
# ==========================================================

def validate_configuration():
    """Validate critical configuration on startup."""
    errors = []
    warnings = []

    # Check watch directories
    watch_dirs_env = os.getenv("WATCH_DIRECTORIES", "")
    if not watch_dirs_env:
        watch_dirs = [
            os.path.expanduser(d) for d in [
                "~/Downloads",
                "~/Documents",
                "~/Desktop"
            ]
        ]
        warnings.append(
            "WATCH_DIRECTORIES not set. Using defaults: "
            f"{', '.join(watch_dirs)}"
        )
    else:
        watch_dirs = [
            os.path.expanduser(d.strip())
            for d in watch_dirs_env.split(",")
            if d.strip()
        ]

        # Validate each directory exists and is accessible
        for directory in watch_dirs:
            if not os.path.exists(directory):
                errors.append(
                    f"Watch directory does not exist: {directory}"
                )
            elif not os.path.isdir(directory):
                errors.append(
                    f"Watch path is not a directory: {directory}"
                )
            elif not os.access(directory, os.R_OK):
                errors.append(
                    f"Watch directory is not readable: {directory}"
                )

    # Check LM Studio configuration
    lm_studio_url = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1")

    # Return results
    return {
        "watch_directories": watch_dirs,
        "lm_studio_url": lm_studio_url,
        "errors": errors,
        "warnings": warnings,
    }


# Watched directories - load from .env or use defaults
WATCH_DIRECTORIES = [
    d.strip()
    for d in (
        os.getenv(
            "WATCH_DIRECTORIES",
            f"{os.path.expanduser('~/Downloads')},"
            f"{os.path.expanduser('~/Documents')},"
            f"{os.path.expanduser('~/Desktop')}"
        ).split(",")
    )
    if d.strip()
]

# Expand ~ to user home directory
WATCH_DIRECTORIES = [
    os.path.expanduser(d) for d in WATCH_DIRECTORIES
]

WATCHER_DEBOUNCE_SECONDS = float(
    os.getenv("WATCHER_DEBOUNCE_SECONDS", "2.0")
)


# ==========================================================
# FILE WATCHER
# ==========================================================

def _sync_then_watch(directory_path: str, debounce_seconds: float):
    """
    Runs in its own background thread, one per watched
    directory:

    1. Runs a one-time apply_file_sync() so any changes made
       while the app wasn't running get picked up immediately
       on startup, instead of waiting for the next live
       filesystem event.
    2. Starts a watchdog observer for this directory. This
       blocks forever, which is fine since it already has its
       own dedicated daemon thread.
    """

    try:
        logger.info(f"Startup sync: {directory_path}")

        result = apply_file_sync(directory_path)

        logger.info(
            f"Startup sync complete for {directory_path} -- "
            f"New: {result['new_inserted']} | "
            f"Modified: {result['modified_updated']} | "
            f"Removed: {result['missing_removed']} | "
            f"Unchanged: {result['unchanged']}"
        )

        if result.get("errors"):
            logger.warning(
                f"Startup sync errors for {directory_path}: "
                f"{len(result['errors'])}"
            )

    except Exception as e:
        logger.error(
            f"Startup sync failed for {directory_path}: {e}",
            exc_info=True
        )

    start_file_watcher(
        directory_path,
        debounce_seconds=debounce_seconds,
    )


def start_watcher_background():
    for directory in WATCH_DIRECTORIES:
        watcher_thread = Thread(
            target=_sync_then_watch,
            args=(directory, WATCHER_DEBOUNCE_SECONDS),
            daemon=True,
            name=(
                "LDM-File-Watcher-"
                f"{os.path.basename(directory.rstrip('/'))}"
            ),
        )

        watcher_thread.start()

        logger.info(
            f"File watcher started for: {directory}"
        )


# ==========================================================
# FASTAPI LIFESPAN
# ==========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Starting Local Directory Management System...")

    # ------------------------------------------------------
    # CONFIGURATION VALIDATION
    # ------------------------------------------------------

    config_result = validate_configuration()

    if config_result["errors"]:
        logger.error("Configuration validation failed:")
        for error in config_result["errors"]:
            logger.error(f"  ✗ {error}")
        raise RuntimeError(
            "Configuration validation failed. "
            "Please check your environment variables."
        )

    for warning in config_result["warnings"]:
        logger.warning(f"  ⚠ {warning}")

    logger.info(f"Configuration valid. Watching {len(WATCH_DIRECTORIES)} directories:")
    for directory in WATCH_DIRECTORIES:
        logger.info(f"  • {directory}")

    # ------------------------------------------------------
    # DATABASE
    # ------------------------------------------------------

    create_tables()

    logger.info("Database initialized.")

    # ------------------------------------------------------
    # FILE WATCHER
    # ------------------------------------------------------

    start_watcher_background()

    logger.info("LDM System started.")

    yield

    logger.info("LDM System shutting down...")


# ==========================================================
# FASTAPI APPLICATION
# ==========================================================

app = FastAPI(
    title="Local Directory Management System",
    version="1.0.0",
    lifespan=lifespan,
)

# Add rate limiter to app
app.state.limiter = limiter

# Register exception handler for rate limiting
from slowapi.errors import RateLimitExceeded
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)


# ==========================================================
# CORS
# ==========================================================
#
# The Flutter desktop build doesn't need CORS, but a Flutter
# web build (or Chrome debug target) fails every request without
# it -- including all /rag/* calls -- with an opaque
# "XMLHttpRequest error".
#
# SECURITY NOTE: this API is unauthenticated and exposes
# destructive operations (delete file, delete folder, delete
# duplicates). Origins are therefore restricted to loopback
# rather than "*", and the server should stay bound to
# 127.0.0.1. Do not widen this list or bind to 0.0.0.0 without
# adding authentication first.
_LOOPBACK_ORIGIN_PATTERN = (
    r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=_LOOPBACK_ORIGIN_PATTERN,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*", "X-API-Key"],  # Allow API key header
)


# ==========================================================
# RATE LIMITING
# ==========================================================

class RateLimitMiddleware:
    """
    Simple in-memory rate limiter (requests per minute per IP).
    For production, use Redis-based rate limiting.
    """

    def __init__(self, app, requests_per_minute: int = RATE_LIMIT_PER_MINUTE):
        self.app = app
        self.requests_per_minute = requests_per_minute
        self.requests: dict[str, list[float]] = defaultdict(list)

    async def __call__(self, scope, receive, send):
        """ASGI middleware for rate limiting."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Get client IP
        client_ip = scope.get("client", ("unknown", 0))[0]

        # Get current time
        current_time = time()

        # Clean old requests (older than 1 minute)
        self.requests[client_ip] = [
            req_time for req_time in self.requests[client_ip]
            if current_time - req_time < 60
        ]

        # Check if limit exceeded
        if len(self.requests[client_ip]) >= self.requests_per_minute:
            logger.warning(
                f"Rate limit exceeded for IP {client_ip} "
                f"({len(self.requests[client_ip])} requests in last minute)"
            )
            # Return 429 Too Many Requests
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [[b"content-type", b"application/json"]],
            })
            await send({
                "type": "http.response.body",
                "body": b'{"success": false, "error": "Rate limit exceeded. Max 60 requests per minute."}',
            })
            return

        # Record this request
        self.requests[client_ip].append(current_time)

        # Process request
        await self.app(scope, receive, send)


app.add_middleware(RateLimitMiddleware, requests_per_minute=RATE_LIMIT_PER_MINUTE)


# ==========================================================
# REQUEST MODEL
# ==========================================================

class ChatRequest(BaseModel):
    message: str


class CreateFolderRequest(BaseModel):
    parent_path: str
    folder_name: str


class FolderPathRequest(BaseModel):
    folder_path: str


class RenameFolderRequest(BaseModel):
    folder_path: str
    new_name: str


class MoveFolderRequest(BaseModel):
    source_path: str
    destination_parent: str


class DirectoryPathRequest(BaseModel):
    directory_path: str


class FilePathRequest(BaseModel):
    file_path: str


class RagSearchRequest(BaseModel):
    query: str
    filename: str | None = None
    top_k: int = 5


class RagIndexRequest(BaseModel):
    limit: int | None = None
    force: bool = False
    prune: bool = True


class RagAskRequest(BaseModel):
    query: str
    conversation_id: str = "default"
    top_k: int = 8


class ConversationIdRequest(BaseModel):
    conversation_id: str = "default"


# ==========================================================
# HEALTH & STATUS
# ==========================================================

@app.get("/")
def home():
    return {
        "message":
            "Local Directory Management System API is running."
    }


@app.get("/health")
def health():
    """
    Health check endpoint for monitoring and orchestration.
    Returns detailed status of all subsystems.
    """
    try:
        # Check database
        db_ok = count_indexed_files() is not None
    except Exception:
        db_ok = False

    # Check RAG
    try:
        rag_stats = rag_service.stats()
        rag_ok = rag_stats is not None
    except Exception:
        rag_ok = False

    # Check LM Studio
    try:
        llm_health = qa.health()
        llm_ok = llm_health.get("reachable", False)
    except Exception:
        llm_ok = False

    overall_ok = db_ok and rag_ok

    return {
        "status": "healthy" if overall_ok else "degraded",
        "timestamp": time(),
        "components": {
            "database": "ok" if db_ok else "error",
            "rag": "ok" if rag_ok else "error",
            "llm": "ok" if llm_ok else "error",
        },
        "watch_directories": len(WATCH_DIRECTORIES),
    }


@app.get("/config/status")
def config_status():
    """
    Returns current configuration (safe to expose).
    Useful for multi-user debugging.
    """
    return {
        "watch_directories": WATCH_DIRECTORIES,
        "watcher_debounce_seconds": WATCHER_DEBOUNCE_SECONDS,
        "indexed_files": count_indexed_files(),
        "rate_limit_per_minute": RATE_LIMIT_PER_MINUTE,
    }


# ==========================================================
# CHAT
# ==========================================================

@app.post("/chat")
def chat(request: ChatRequest):

    agent_response = ask_agent(
        request.message
    )

    return {
        "response": agent_response
    }


# ==========================================================
# INDEXED FILE COUNT
# ==========================================================

@app.get("/indexed-files")
def indexed_files():

    return {
        "total": count_indexed_files()
    }


# ==========================================================
# RAG VECTOR COUNT
# ==========================================================

@app.get("/rag/stats")
def rag_stats():
    """
    Return statistics about the local FAISS
    vector store.
    """

    try:

        stats = rag_service.stats()

        return {
            "success": True,
            "vectors": stats["vectors"],
            "chunks": stats["chunks"],
            "files": stats["files"],
        }

    except Exception as e:

        return {
            "success": False,
            "vectors": 0,
            "chunks": 0,
            "files": 0,
            "error": str(e),
        }


# ==========================================================
# RAG HEALTH
# ==========================================================

@app.get("/rag/health")
def rag_health():
    """
    Diagnose the whole RAG path in one call: how much is
    indexed, and whether the local LM Studio model that turns
    retrieved chunks into an answer is actually reachable.

    This exists because "I couldn't generate an answer" used to
    be indistinguishable from "nothing was retrieved" -- the
    real cause (LM Studio not running, or MODEL_NAME not
    matching the loaded model) was swallowed.
    """

    try:
        store = rag_service.stats()
    except Exception as e:
        store = {"error": str(e)}

    llm = qa.health()

    problems = []

    if not store.get("vectors"):
        problems.append(
            "No documents are indexed. POST /rag/index to build "
            "the vector store."
        )

    if not llm["reachable"]:
        problems.append(
            f"LM Studio is not reachable at {llm['base_url']}. "
            f"Start its local server and load a model."
        )

    elif llm["configured_model"] not in llm["available_models"]:
        problems.append(
            f"MODEL_NAME='{llm['configured_model']}' is not "
            f"loaded. Using '{llm['resolved_model']}' instead. "
            f"Loaded: {llm['available_models']}"
        )

    return {
        "success": not problems,
        "store": store,
        "llm": llm,
        "problems": problems,
    }


# ==========================================================
# RAG SEMANTIC SEARCH
# ==========================================================

@app.post("/rag/search")
def rag_search(request: RagSearchRequest):
    """
    Direct semantic search over indexed documents (no agent /
    tool-calling involved) -- returns matching chunks with
    their source files.
    """

    try:
        file_path = None

        # Resolve filename through database, if given.
        if request.filename:

            row = search_exact_file(request.filename)

            if row is None:
                return {
                    "success": True,
                    "found": False,
                    "query": request.query,
                    "count": 0,
                    "results": [],
                    "sources": [],
                    "message": (
                        f"No indexed file found named "
                        f"'{request.filename}'."
                    ),
                }

            file_path = row["path"]

        results = rag_service.search(
            query=request.query,
            top_k=request.top_k,
            file_path=file_path,
        )

        sources = []

        # Results are returned in BOTH shapes: the nested
        # {"score", "metadata"} form this endpoint has always
        # used, plus the flat file_path/file_name/text/score keys
        # that /rag/ask returns, so the Flutter result cards can
        # render either endpoint without a special case.
        flattened = []

        for result in results:
            metadata = result.get("metadata", {})
            source = metadata.get("file_path")

            if source and source not in sources:
                sources.append(source)

            if not source:
                continue

            flattened.append(
                {
                    "file_path": source,
                    "file_name": os.path.basename(source),
                    "text": metadata.get("text", "") or "",
                    "score": result.get("score"),
                }
            )

        return {
            "success": True,
            "found": bool(results),
            "query": request.query,
            "count": len(results),
            "results": results,
            "matches": flattened,
            "sources": sources,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# RAG ASK (grounded answer + conversation memory)
#
# Unlike /chat, this does NOT go through the Strands agent --
# there's no tool-calling round trip and no ~20 tool
# definitions sent to the model on every request. It calls
# the local LM Studio model directly (qa_service) with just
# the retrieved chunks and a short window of recent
# conversation history, which is significantly cheaper in
# both tokens and latency for a document Q&A page.
# ==========================================================

# Filename detection lives in backend/rag/query_target.py -- see
# that module for why a single greedy regex was wrong here.

@app.post("/rag/ask")
def rag_ask(request: RagAskRequest):
    """
    Ask a question against the indexed documents and get a
    single grounded, synthesized answer plus its supporting
    sources -- with short-term conversation memory so
    follow-up questions ("what about its pricing?") work.
    """

    query = (request.query or "").strip()

    if not query:
        return {
            "success": True,
            "query": query,
            "answer": "",
            "sources": [],
        }

    top_k = request.top_k if request.top_k and request.top_k > 0 else 3
    top_k = min(top_k, 10)

    try:

        # -------------------------------------------------
        # FILENAME-TARGETED QUERY
        #
        # If the question explicitly names a file (e.g.
        # "give me the details of NID.pdf"), a generic
        # top-k semantic search over ALL indexed chunks can
        # miss it -- the query text doesn't closely match
        # the file's content embeddings. When the named file
        # is actually indexed, search only within it instead.
        # -------------------------------------------------

        target_file_path = resolve_target_file(
            query,
            rag_service.find_indexed_file,
        )

        if target_file_path:
            results = rag_service.search(
                query=query,
                top_k=top_k,
                file_path=target_file_path,
            )

            # A named file with no strong match shouldn't dead-end
            # the question -- fall back to searching everything.
            if not results:
                results = rag_service.search(
                    query=query,
                    top_k=top_k,
                )
        else:
            results = rag_service.search(
                query=query,
                top_k=top_k,
            )

        history = get_history(request.conversation_id)

        answer, source_filenames = answer_from_context(
            question=query,
            results=results,
            history=history,
        )

        # Persist this turn for future follow-up questions.
        append_turn(request.conversation_id, "user", query)
        append_turn(request.conversation_id, "assistant", answer)

        # Structured sources (file + snippet + score), same
        # shape the RAG Search page already renders as cards.
        sources = []

        for result in results:

            metadata = result.get("metadata", {})
            file_path = metadata.get("file_path", "") or ""

            if not file_path:
                continue

            sources.append(
                {
                    "file_path": file_path,
                    "file_name": os.path.basename(file_path),
                    "text": metadata.get("text", "") or "",
                    "score": result.get("score"),
                }
            )

        return {
            "success": True,
            "query": query,
            "answer": answer,
            "sources": sources,
        }

    except Exception as e:

        return {
            "success": False,
            "query": query,
            "answer": None,
            "sources": [],
            "error": str(e),
        }


@app.post("/rag/ask/reset")
def rag_ask_reset(request: ConversationIdRequest):
    """
    Clear a RAG Search conversation's history (the "New
    conversation" action).
    """

    cleared = clear_history(request.conversation_id)

    return {
        "success": True,
        "cleared": cleared,
    }


# ==========================================================
# RAG INDEXING
# ==========================================================

@app.post("/rag/index")
def rag_index(request: RagIndexRequest):
    """
    (Re)indexes supported files into the RAG vector store.

    force=True re-reads and re-embeds every file (use this after
    changing text extraction). prune=True first drops chunks
    whose source file no longer exists.
    """

    try:
        pruned = (
            rag_service.prune_missing_files()
            if request.prune
            else {"files_removed": 0, "chunks_removed": 0}
        )

        result = rag_service.index_supported_files(
            limit=request.limit,
            force=request.force,
        )

        return {
            "success": True,
            **result,
            **pruned,
            **rag_service.stats(),
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# ==========================================================
# DASHBOARD STATISTICS
# ==========================================================

@app.get("/dashboard/stats")
def dashboard_stats():

    # ------------------------------------------------------
    # SQLite indexed files
    # ------------------------------------------------------

    indexed_count = count_indexed_files()

    # ------------------------------------------------------
    # Duplicate groups (cached for 5 minutes)
    # ------------------------------------------------------

    def _compute_duplicates():
        result = find_duplicate_files_tool()
        if result.get("success"):
            return int(result.get("total_duplicate_groups_found", 0))
        return 0

    duplicate_groups = cache_get_or_compute(
        "dashboard_duplicate_groups",
        _compute_duplicates,
        ttl=300  # 5 minute cache
    )

    # ------------------------------------------------------
    # RAG vectors
    # ------------------------------------------------------

    try:

        rag_vectors = int(
            rag_service.stats()["vectors"]
        )

    except Exception:

        rag_vectors = 0

    # ------------------------------------------------------
    # Sync status
    # ------------------------------------------------------

    sync_status = "Ready"

    return {
        "indexed_files": indexed_count,
        "duplicate_groups": duplicate_groups,
        "rag_vectors": rag_vectors,
        "sync_status": sync_status,
    }


# ==========================================================
# RECENT FILES
# ==========================================================

@app.get("/files/recent")
def recent_files():

    files = get_all_files()

    files = sorted(
        files,
        key=lambda file_info: (
            file_info.get("modified_at", 0) or 0
        ),
        reverse=True,
    )

    return {
        "files": files[:10],
    }

# ==========================================================
# ALL FILES (search, filter, sort, pagination)
# ==========================================================

# Fields the client is allowed to sort by, mapped to the
# corresponding key on each file dict.
_FILES_SORT_FIELDS = {
    "name": "name",
    "size": "size",
    "modified_at": "modified_at",
    "created_at": "created_at",
    "extension": "extension",
}

# Fields that are numeric and should be sorted as numbers,
# not strings.
_FILES_NUMERIC_SORT_FIELDS = {"size", "modified_at", "created_at"}


def _file_sort_key(file_info: dict, sort_field: str):
    value = file_info.get(sort_field)

    if sort_field in _FILES_NUMERIC_SORT_FIELDS:
        try:
            return float(value) if value is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    return str(value or "").lower()


@app.get("/files")
def all_files(
    search: str = "",
    extension: str = "",
    sort_by: str = "modified_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 50,
):

    files = get_all_files()

    # ------------------------------------------------------
    # Search (matches name or path, case-insensitive)
    # ------------------------------------------------------

    search = search.strip().lower()

    if search:

        files = [
            file_info
            for file_info in files
            if search in str(file_info.get("name", "")).lower()
            or search in str(file_info.get("path", "")).lower()
        ]

    # ------------------------------------------------------
    # Filter by extension (exact match, case-insensitive)
    # ------------------------------------------------------

    extension = extension.strip().lower()

    if extension:

        files = [
            file_info
            for file_info in files
            if str(file_info.get("extension", "")).lower()
            == extension
        ]

    # ------------------------------------------------------
    # Sort
    # ------------------------------------------------------

    sort_field = _FILES_SORT_FIELDS.get(
        sort_by, "modified_at"
    )

    files = sorted(
        files,
        key=lambda file_info: _file_sort_key(
            file_info, sort_field
        ),
        reverse=(sort_order.lower() != "asc"),
    )

    # ------------------------------------------------------
    # Paginate
    # ------------------------------------------------------

    total_files = len(files)

    page = max(1, page)
    page_size = max(1, min(page_size, 200))

    total_pages = (
        ceil(total_files / page_size)
        if total_files
        else 1
    )

    start = (page - 1) * page_size
    end = start + page_size

    page_files = files[start:end]

    return {
        "success": True,
        "count": total_files,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "files": page_files,
    }


# ==========================================================
# FILE EXTENSIONS (for filter dropdown)
# ==========================================================

@app.get("/files/extensions")
def file_extensions():

    files = get_all_files()

    extensions = sorted(
        {
            str(file_info.get("extension") or "")
            .strip()
            .lower()
            for file_info in files
            if file_info.get("extension")
        }
    )

    return {
        "success": True,
        "extensions": extensions,
    }


@app.post("/files/open")
def open_file_endpoint(request: FilePathRequest):
    """
    Opens a file with the OS default application. Indexed
    paths can go stale (file moved/deleted since indexing),
    so this checks existence first and returns a clean error
    rather than letting open_file() silently no-op.
    """

    file_path = request.file_path

    # Validate path format and safety
    try:
        validate_file_path(file_path)
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }

    if not os.path.isfile(file_path):
        return {
            "success": False,
            "error": (
                "File not found. It may have been moved "
                "or deleted."
            ),
        }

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


@app.delete("/files")
def delete_file_endpoint(request: FilePathRequest):
    """
    Deletes a file from disk (and its DB/RAG records via
    delete_file()). Same staleness check as open -- an
    indexed path may no longer exist.
    """

    file_path = request.file_path

    # Validate path format and safety
    try:
        validate_file_path(file_path)
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }

    if not os.path.isfile(file_path):
        return {
            "success": False,
            "error": (
                "File not found. It may have already been "
                "moved or deleted."
            ),
        }

    try:
        result = delete_file(file_path)

        if result is False:
            return {
                "success": False,
                "error": "Could not delete file.",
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
# DUPLICATES (paginated)
# ==========================================================

@app.get("/duplicates")
def duplicates(page: int = 1, page_size: int = 20):

    # ------------------------------------------------------
    # Clamp inputs to sane values
    # ------------------------------------------------------

    page = max(1, page)
    page_size = max(1, min(page_size, 100))

    try:

        all_groups = get_all_duplicate_groups()

    except Exception as e:

        return {
            "success": False,
            "duplicate_groups": [],
            "total_duplicate_groups_found": 0,
            "returned_duplicate_groups": 0,
            "page": page,
            "page_size": page_size,
            "total_pages": 0,
            "error": str(e),
        }

    total_groups = len(all_groups)

    total_pages = (
        ceil(total_groups / page_size)
        if total_groups
        else 1
    )

    start = (page - 1) * page_size
    end = start + page_size

    page_groups = all_groups[start:end]

    return {
        "success": True,
        "total_duplicate_groups_found": total_groups,
        "returned_duplicate_groups": len(page_groups),
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "duplicate_groups": page_groups,
    }


# ==========================================================
# FOLDERS
# ==========================================================
#
# There's no dedicated "folders" listing in the database
# service that was available when this was written, so folder
# info is derived from the indexed files themselves (every
# file row has a `parent` directory). This means a folder only
# shows up here once it contains at least one indexed file --
# an empty folder you just created won't appear until you add
# a file to it or run POST /folders/index on it.
# ==========================================================

def _derive_folder_stats(files, root_prefix=None):
    """
    Group indexed files by their parent directory and compute
    per-folder stats (file count, total size, last modified).

    If root_prefix is given, only folders at or under that
    directory are included.
    """

    folder_map = {}

    for file_info in files:
        parent = str(file_info.get("parent") or "").rstrip(
            "/\\"
        )

        if not parent:
            continue

        if root_prefix:
            root = root_prefix.rstrip("/\\")

            if not (
                parent == root
                or parent.startswith(root + os.sep)
            ):
                continue

        stats = folder_map.setdefault(
            parent,
            {
                "file_count": 0,
                "total_size": 0,
                "last_modified": 0.0,
            },
        )

        stats["file_count"] += 1

        try:
            stats["total_size"] += int(
                file_info.get("size") or 0
            )
        except (TypeError, ValueError):
            pass

        try:
            modified = float(
                file_info.get("modified_at") or 0
            )
        except (TypeError, ValueError):
            modified = 0.0

        if modified > stats["last_modified"]:
            stats["last_modified"] = modified

    folders = []

    for path, stats in folder_map.items():
        folders.append(
            {
                "path": path,
                "name": os.path.basename(path) or path,
                "parent": os.path.dirname(path),
                "file_count": stats["file_count"],
                "total_size": stats["total_size"],
                "last_modified": stats["last_modified"],
            }
        )

    return sorted(folders, key=lambda f: f["path"])


@app.get("/folders")
def list_folders(search: str = ""):

    files = get_all_files()

    folders = _derive_folder_stats(files)

    search = search.strip().lower()

    if search:
        folders = [
            f
            for f in folders
            if search in f["name"].lower()
            or search in f["path"].lower()
        ]

    return {
        "success": True,
        "count": len(folders),
        "folders": folders,
    }


@app.get("/folders/contents")
def folder_contents(path: str):
    """
    Direct children (files + immediate subfolders) of the
    given indexed directory.
    """

    normalized = path.rstrip("/\\")

    files = get_all_files()

    direct_files = [
        file_info
        for file_info in files
        if str(file_info.get("parent") or "").rstrip(
            "/\\"
        )
        == normalized
    ]

    subfolder_names = set()

    for file_info in files:
        parent = str(file_info.get("parent") or "")

        if not parent.startswith(normalized + os.sep):
            continue

        remainder = parent[len(normalized) + 1 :]
        first_segment = remainder.split(os.sep)[0]

        if first_segment:
            subfolder_names.add(first_segment)

    subfolders = []

    for name in sorted(subfolder_names):
        sub_path = os.path.join(normalized, name)

        nested_stats = _derive_folder_stats(
            files, root_prefix=sub_path
        )

        total_files = sum(
            f["file_count"] for f in nested_stats
        )

        subfolders.append(
            {
                "path": sub_path,
                "name": name,
                "file_count": total_files,
            }
        )

    return {
        "success": True,
        "path": normalized,
        "subfolders": subfolders,
        "files": direct_files,
    }


@app.post("/folders")
def create_folder_endpoint(request: CreateFolderRequest):

    # Validate paths
    try:
        validate_folder_path(request.parent_path)
        validate_file_name(request.folder_name)
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }

    try:
        result = create_folder(
            request.parent_path,
            request.folder_name,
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


@app.delete("/folders")
def delete_folder_endpoint(request: FolderPathRequest):

    # Validate path
    try:
        validate_folder_path(request.folder_path)
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }

    try:
        result = delete_folder(request.folder_path)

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


@app.post("/folders/rename")
def rename_folder_endpoint(request: RenameFolderRequest):
    """
    Renames a folder on disk directly (os.rename). The file
    service only exposes rename_file(), not a folder-aware
    equivalent that also patches every affected row in
    SQLite -- so after renaming, call POST /folders/sync
    with the new path to reconcile the database.
    """

    old_path = request.folder_path.rstrip("/\\")

    if not os.path.isdir(old_path):
        return {
            "success": False,
            "error": "Folder does not exist.",
        }

    new_path = os.path.join(
        os.path.dirname(old_path),
        request.new_name,
    )

    if os.path.exists(new_path):
        return {
            "success": False,
            "error": (
                "A folder with that name already exists."
            ),
        }

    try:
        os.rename(old_path, new_path)

        return {
            "success": True,
            "old_path": old_path,
            "new_path": new_path,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@app.post("/folders/move")
def move_folder_endpoint(request: MoveFolderRequest):
    """
    Moves a folder (and everything inside it) into a new
    parent directory. Same caveat as rename -- call
    POST /folders/sync afterward so the database reflects
    the new paths.
    """

    source = request.source_path.rstrip("/\\")
    destination_parent = (
        request.destination_parent.rstrip("/\\")
    )

    if not os.path.isdir(source):
        return {
            "success": False,
            "error": "Source folder does not exist.",
        }

    if not os.path.isdir(destination_parent):
        return {
            "success": False,
            "error": "Destination folder does not exist.",
        }

    new_path = os.path.join(
        destination_parent,
        os.path.basename(source),
    )

    if os.path.exists(new_path):
        return {
            "success": False,
            "error": (
                "A folder with that name already exists "
                "at the destination."
            ),
        }

    try:
        shutil.move(source, new_path)

        return {
            "success": True,
            "old_path": source,
            "new_path": new_path,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@app.post("/folders/open")
def open_folder_endpoint(request: FolderPathRequest):

    try:
        result = open_folder(request.folder_path)

        return {
            "success": True,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@app.post("/folders/index")
def index_folder_endpoint(request: DirectoryPathRequest):
    """
    Scans and indexes a directory into SQLite (does not
    touch the RAG vector store -- use /folders/sync for
    the full pipeline).
    """

    try:
        result = index_folder(request.directory_path)

        return {
            "success": True,
            "directory": request.directory_path,
            "result": result,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@app.post("/folders/sync")
def sync_folder_endpoint(request: DirectoryPathRequest):
    """
    Synchronizes filesystem, SQLite and RAG for a directory.
    Run this after rename/move/index operations.
    """

    try:
        result = apply_file_sync(request.directory_path)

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
# SYNC (all watched directories)
# ==========================================================

@app.get("/sync/directories")
def sync_directories():
    """
    The full set of directories that are watched live and
    synced on startup.
    """

    return {
        "success": True,
        "directories": WATCH_DIRECTORIES,
    }


@app.post("/sync/all")
def sync_all():
    """
    Runs apply_file_sync() across every watched directory,
    not just one. Use this for a manual "Sync Now" action
    that covers your whole indexed set.
    """

    results = []
    errors = []

    for directory in WATCH_DIRECTORIES:

        try:
            result = apply_file_sync(directory)
            results.append(result)

        except Exception as e:
            errors.append(
                {
                    "directory": directory,
                    "error": str(e),
                }
            )

    return {
        "success": len(errors) == 0,
        "directories": WATCH_DIRECTORIES,
        "results": results,
        "errors": errors,
    }
