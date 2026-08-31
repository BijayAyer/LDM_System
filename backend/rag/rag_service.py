"""
rag_service.py

Handles:
- Reading supported documents
- Chunking text
- Creating embeddings
- Storing embeddings in FAISS
- Semantic search
- Automatic indexing from SQLite
- RAG synchronization
"""

import os

from backend.rag.chunker import chunk_text
from backend.rag.embeddings import (
    EMBEDDING_DIMENSION,
    create_embedding,
    create_embeddings,
)
from backend.rag.vector_store import VectorStore

from backend.services.file_service import (
    DocumentReadError,
    read_pdf,
    read_docx,
    read_text_file,
)


SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt",
    ".md",
}

# Chunks shorter than this are almost always page numbers,
# headers or extraction noise. Embedding them adds nothing but
# competes for top-k slots against real content.
MIN_CHUNK_CHARS = 40


class RAGService:
    """
    Handles document semantic indexing and search.
    """

    def __init__(self):
        self.vector_store = VectorStore(
            dimension=EMBEDDING_DIMENSION
        )


    # =====================================================
    # READ DOCUMENT
    # =====================================================

    def read_document(self, file_path: str) -> str:
        """
        Read a supported document and return its text.
        """

        extension = os.path.splitext(
            file_path
        )[1].lower()

        if extension == ".pdf":
            return read_pdf(file_path)

        if extension == ".docx":
            return read_docx(file_path)

        if extension in {".txt", ".md"}:
            return read_text_file(file_path)

        raise ValueError(
            f"Unsupported file type: {extension}"
        )

    # =====================================================
    # INDEX / REINDEX ONE DOCUMENT
    # =====================================================

    def index_document(
        self,
        file_path: str,
        force: bool = False,
    ):
        """
        Read, chunk, embed, and store one document.

        Behavior:

        - New file → index
        - Existing unchanged file → skip
        - Existing modified file → re-index
        - force=True → always re-index
        """

        file_path = os.path.abspath(
            file_path
        )

        # -------------------------------------------------
        # Validate file
        # -------------------------------------------------

        if not os.path.isfile(file_path):
            return 0

        extension = os.path.splitext(
            file_path
        )[1].lower()

        if extension not in SUPPORTED_EXTENSIONS:
            return 0

        # -------------------------------------------------
        # Current filesystem modification time
        # -------------------------------------------------

        modified_time = os.path.getmtime(
            file_path
        )

        # -------------------------------------------------
        # Check existing RAG chunks
        # -------------------------------------------------

        existing_documents = (
            self.vector_store.get_documents_for_file(
                file_path
            )
        )

        if existing_documents and not force:

            stored_time = (
                existing_documents[0]["metadata"]
                .get("modified_time")
            )

            # Existing metadata may not have
            # modified_time because it was created
            # by the previous RAG implementation.
            if stored_time is not None:

                try:
                    stored_time = float(
                        stored_time
                    )

                    if abs(
                        stored_time
                        - modified_time
                    ) <= 1.0:

                        return 0

                except (
                    TypeError,
                    ValueError,
                ):
                    pass

            # Existing document but timestamp
            # cannot be trusted → rebuild it.
            self.vector_store.remove_document(
                file_path
            )

        elif existing_documents and force:

            # Explicit re-index
            self.vector_store.remove_document(
                file_path
            )

        # -------------------------------------------------
        # Read document
        # -------------------------------------------------

        try:
            text = self.read_document(file_path)

        except DocumentReadError as error:
            # The reader used to return "Failed to read PDF: ..."
            # as the document text, which then got chunked and
            # embedded as if it were real content.
            print(f"[RAG] {error}")
            return 0

        if not text or not text.strip():
            print(
                f"[RAG] Skipped '{file_path}': "
                f"no extractable text found "
                f"(scanned/empty document, or OCR unavailable)"
            )
            return 0

        # -------------------------------------------------
        # Chunk document
        # -------------------------------------------------

        chunks = [
            chunk.strip()
            for chunk in chunk_text(text)
            if chunk and len(chunk.strip()) >= MIN_CHUNK_CHARS
        ]

        if not chunks:
            return 0

        # -------------------------------------------------
        # Embed + store
        #
        # One batched encode and ONE write per document. The
        # previous code embedded chunk-by-chunk and rewrote both
        # the FAISS index and metadata.json after every single
        # chunk -- quadratic work, and a wide window in which a
        # concurrent write could truncate metadata.json.
        # -------------------------------------------------

        embeddings = create_embeddings(chunks)

        metadatas = [
            {
                "file_path": file_path,
                "text": chunk,
                "modified_time": modified_time,
                "chunk_index": position,
            }
            for position, chunk in enumerate(chunks)
        ]

        return self.vector_store.add_many(
            embeddings,
            metadatas,
        )

    # =====================================================
    # REMOVE ONE DOCUMENT FROM RAG
    # =====================================================

    def remove_document(
        self,
        file_path: str,
    ) -> bool:
        """
        Remove all chunks belonging to a file
        from FAISS and metadata.json.
        """

        file_path = os.path.abspath(file_path)

        removed = self.vector_store.remove_document(file_path)

        return removed > 0

    # =====================================================
    # INDEX SUPPORTED FILES FROM SQLITE
    # =====================================================

    def index_supported_files(
        self,
        limit: int | None = None,
        force: bool = False,
    ):
        """
        Index supported documents from the SQLite files table.

        force=True re-reads and re-embeds every file, which is
        the way to rebuild the store after an extraction fix.
        """

        from backend.database.database import (
            get_connection
        )

        connection = get_connection()
        cursor = connection.cursor()

        query = """
            SELECT path, extension
            FROM files
            WHERE LOWER(extension)
            IN ('.pdf', '.docx', '.txt', '.md')
            ORDER BY path
        """

        if limit is not None:

            query += " LIMIT ?"

            cursor.execute(
                query,
                (limit,),
            )

        else:

            cursor.execute(query)

        rows = cursor.fetchall()

        connection.close()

        indexed_files = 0
        indexed_chunks = 0
        skipped_files = 0
        failed_files = 0

        total = len(rows)

        for position, row in enumerate(rows, start=1):

            file_path = row["path"]

            if not os.path.isfile(file_path):
                skipped_files += 1
                continue

            try:

                chunks = self.index_document(
                    file_path,
                    force=force,
                )

                if chunks > 0:

                    indexed_files += 1
                    indexed_chunks += chunks

                    if indexed_files % 25 == 0:
                        print(
                            f"[RAG] Indexed {indexed_files} "
                            f"file(s), {indexed_chunks} chunk(s) "
                            f"({position}/{total} scanned)"
                        )

                else:
                    skipped_files += 1

            except Exception as e:

                failed_files += 1

                print(
                    f"[RAG] Failed to index "
                    f"{file_path}: {e}"
                )

        return {
            "files_indexed": indexed_files,
            "chunks_indexed": indexed_chunks,
            "files_skipped": skipped_files,
            "files_failed": failed_files,
            "files_scanned": total,
        }

    # =====================================================
    # PRUNE DELETED FILES
    # =====================================================

    def prune_missing_files(self) -> dict:
        """
        Drop chunks whose source file no longer exists.

        Without this, deleting a file leaves its chunks in the
        store forever and they keep winning top-k slots against
        documents that are actually still on disk.
        """

        removed_files = 0
        removed_chunks = 0

        for stored_path in self.vector_store.indexed_file_paths():

            if os.path.isfile(stored_path):
                continue

            removed = self.vector_store.remove_document(
                stored_path,
                flush=False,
            )

            if removed:
                removed_files += 1
                removed_chunks += removed

        if removed_files:
            self.vector_store.save()

            print(
                f"[RAG] Pruned {removed_chunks} chunk(s) from "
                f"{removed_files} missing file(s)."
            )

        return {
            "files_removed": removed_files,
            "chunks_removed": removed_chunks,
        }

    # =====================================================
    # SYNC ONE FILE
    # =====================================================

    def sync_file(
        self,
        file_path: str,
    ):
        """
        Synchronize one file with the RAG store.
        """

        file_path = os.path.abspath(
            file_path
        )

        # -------------------------------------------------
        # Missing
        # -------------------------------------------------

        if not os.path.isfile(
            file_path
        ):

            removed = self.remove_document(
                file_path
            )

            return {
                "status": (
                    "removed"
                    if removed
                    else "missing"
                ),
                "chunks": 0,
            }

        # -------------------------------------------------
        # Unsupported
        # -------------------------------------------------

        extension = os.path.splitext(
            file_path
        )[1].lower()

        if extension not in SUPPORTED_EXTENSIONS:

            return {
                "status": "unsupported",
                "chunks": 0,
            }

        # -------------------------------------------------
        # Check whether document exists
        # -------------------------------------------------

        existing_documents = (
            self.vector_store.get_documents_for_file(
                file_path
            )
        )

        # -------------------------------------------------
        # New document
        # -------------------------------------------------

        if not existing_documents:

            try:

                chunks = self.index_document(
                    file_path
                )

                return {
                    "status": (
                        "indexed"
                        if chunks > 0
                        else "empty"
                    ),
                    "chunks": chunks,
                }

            except Exception as e:

                print(
                    f"RAG sync failed "
                    f"for {file_path}: {e}"
                )

                return {
                    "status": "error",
                    "chunks": 0,
                }

        # -------------------------------------------------
        # Existing document
        # -------------------------------------------------

        try:

            current_modified_time = (
                os.path.getmtime(
                    file_path
                )
            )

            stored_modified_time = (
                existing_documents[0]
                ["metadata"]
                .get("modified_time")
            )

            if stored_modified_time is not None:

                try:

                    stored_modified_time = float(
                        stored_modified_time
                    )

                    if abs(
                        stored_modified_time
                        - current_modified_time
                    ) <= 1.0:

                        return {
                            "status": "unchanged",
                            "chunks": 0,
                        }

                except (
                    TypeError,
                    ValueError,
                ):
                    pass

            # -------------------------------------------------
            # File changed → re-index
            # -------------------------------------------------

            chunks = self.index_document(
                file_path,
                force=True,
            )

            return {
                "status": "updated",
                "chunks": chunks,
            }

        except Exception as e:

            print(
                f"RAG sync failed "
                f"for {file_path}: {e}"
            )

            return {
                "status": "error",
                "chunks": 0,
            }

    # =====================================================
    # SEMANTIC SEARCH
    # =====================================================

    def search(
        self,
        query: str,
        top_k: int = 5,
        file_path: str | None = None,
        min_score: float | None = None,
    ):
        """
        Perform semantic search.
        """

        if not query or not query.strip():
            return []

        query_embedding = create_embedding(query)

        return self.vector_store.search(
            query_embedding,
            top_k=top_k,
            file_path=file_path,
            min_score=min_score,
        )

    # =====================================================
    # FIND AN INDEXED FILE BY NAME
    # =====================================================

    def find_indexed_file(self, filename: str) -> str | None:
        """
        Resolve a bare filename (e.g. "NID.pdf") to the indexed
        absolute path, case-insensitively.
        """

        if not filename:
            return None

        wanted = filename.strip().lower()

        if not wanted:
            return None

        for stored_path in self.vector_store.indexed_file_paths():

            if os.path.basename(stored_path).lower() == wanted:
                return stored_path

        return None

    # =====================================================
    # STATS
    # =====================================================

    def stats(self) -> dict:
        """Return vector-store size information."""

        return self.vector_store.stats()


# ==========================================================
# GLOBAL RAG SERVICE INSTANCE
# ==========================================================

rag_service = RAGService()
