"""
vector_store.py

Persistent local FAISS vector store.

Hardening notes (these exist because the store was previously
corrupted in production):

1. ATOMIC WRITES. metadata.json / faiss.index are written to a
   temporary file and then os.replace()'d into place. A crash or
   a concurrent write can no longer leave a half-written JSON
   file behind.

2. THREAD SAFETY. The file watcher runs in several background
   threads while FastAPI serves requests from its own threads.
   Every read and every mutation now happens under one RLock,
   so two threads can't interleave writes to the same files.

3. SELF-HEALING LOAD. If metadata.json is truncated, as many
   complete records as possible are recovered (records are
   appended in FAISS row order, so a prefix is always valid),
   and the corrupt file is backed up rather than discarded.

4. ALIGNMENT GUARD. documents[i] must describe index row i. If
   the two ever diverge, both are truncated to the common
   prefix instead of silently returning the wrong chunk text --
   or raising IndexError -- for every search.

5. PATH INDEX. File lookups use a prebuilt dict instead of
   calling Path.resolve() on every stored chunk. Resolving
   ~10k paths touches the filesystem ~10k times and made every
   query and every indexed file noticeably slower.

6. BATCHED SAVES. Callers can add many vectors and flush once
   (add_many / the `flush` argument) instead of rewriting both
   files -- tens of megabytes -- once per chunk.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path

import faiss
import numpy as np


# ==========================================================
# DEFAULT STORAGE LOCATION
# ==========================================================

# Anchored to this file, NOT to the current working directory.
# The previous relative paths ("backend/rag/data/...") silently
# created a second, empty store whenever the server was started
# from any directory other than the repository root.
_DATA_DIR = Path(__file__).resolve().parent / "data"

DEFAULT_INDEX_PATH = _DATA_DIR / "faiss.index"
DEFAULT_METADATA_PATH = _DATA_DIR / "metadata.json"


# ==========================================================
# PATH NORMALISATION
# ==========================================================

def normalize_path(file_path: str) -> str:
    """
    Normalise a path for comparison without touching the disk.

    Path.resolve() hits the filesystem (and follows symlinks),
    which is far too expensive to do once per stored chunk on
    every single query. abspath+normpath is enough here because
    every path is stored absolute at index time.
    """

    if not file_path:
        return ""

    return os.path.normpath(os.path.abspath(file_path))


class VectorStore:
    """
    Persistent local FAISS vector store (inner-product /
    cosine similarity over L2-normalised embeddings).
    """

    def __init__(
        self,
        dimension: int,
        index_path: str | os.PathLike | None = None,
        metadata_path: str | os.PathLike | None = None,
    ):
        self.dimension = dimension

        self.index_path = Path(
            index_path or DEFAULT_INDEX_PATH
        )

        self.metadata_path = Path(
            metadata_path or DEFAULT_METADATA_PATH
        )

        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)

        # Guards self.index, self.documents and both files.
        self._lock = threading.RLock()

        # normalised file path -> [row indices]
        self._path_index: dict[str, list[int]] = {}

        self._load()

    # =====================================================
    # LOAD
    # =====================================================

    def _load(self):
        """
        Load the FAISS index and metadata, repairing whatever
        can be repaired instead of raising at import time.
        """

        with self._lock:

            self.documents = self._load_metadata()
            self.index = self._load_index()

            self._enforce_alignment()
            self._rebuild_path_index()

            print(
                f"[RAG] Vector store loaded: "
                f"{self.index.ntotal} vectors, "
                f"{len(self.documents)} chunks, "
                f"{len(self._path_index)} files "
                f"({self.metadata_path.parent})"
            )

    # -----------------------------------------------------

    def _load_metadata(self) -> list[dict]:
        """Load metadata.json, recovering a truncated file."""

        if not self.metadata_path.exists():
            return []

        try:
            with open(
                self.metadata_path,
                "r",
                encoding="utf-8",
            ) as file:
                documents = json.load(file)

            if isinstance(documents, list):
                return documents

            print(
                "[RAG] metadata.json is not a list -- "
                "starting from an empty store."
            )

        except (json.JSONDecodeError, UnicodeDecodeError) as error:

            print(
                f"[RAG] metadata.json is corrupt ({error}). "
                f"Attempting recovery..."
            )

            documents = self._recover_metadata()

            self._backup(self.metadata_path, "corrupt")

            print(
                f"[RAG] Recovered {len(documents)} chunk(s) "
                f"from the corrupt metadata file."
            )

            return documents

        except OSError as error:
            print(f"[RAG] Could not read metadata.json: {error}")

        return []

    def _recover_metadata(self) -> list[dict]:
        """
        Salvage every complete JSON object from the start of a
        truncated metadata.json.

        Records are appended in the same order as FAISS rows, so
        a leading run of intact records stays correctly aligned
        with the index; only the tail is lost.
        """

        try:
            raw = self.metadata_path.read_text(
                encoding="utf-8",
                errors="replace",
            )
        except OSError:
            return []

        start = raw.find("[")

        if start == -1:
            return []

        decoder = json.JSONDecoder()
        position = start + 1
        recovered: list[dict] = []

        while position < len(raw):

            while (
                position < len(raw)
                and raw[position] in " \t\r\n,"
            ):
                position += 1

            if position >= len(raw) or raw[position] == "]":
                break

            try:
                document, position = decoder.raw_decode(
                    raw,
                    position,
                )
            except ValueError:
                # Truncated record -- everything after this
                # point is unusable.
                break

            # Stop at the first malformed record rather than
            # skipping it: skipping would shift every later
            # record out of alignment with its FAISS row.
            if (
                not isinstance(document, dict)
                or not document.get("file_path")
                or not document.get("text")
            ):
                break

            recovered.append(document)

        return recovered

    # -----------------------------------------------------

    def _new_index(self):
        """Create an empty inner-product index."""

        return faiss.IndexFlatIP(self.dimension)

    def _load_index(self):
        """Load faiss.index, falling back to an empty index."""

        if not self.index_path.exists():
            return self._new_index()

        try:
            index = faiss.read_index(str(self.index_path))

        except Exception as error:

            print(
                f"[RAG] faiss.index is unreadable ({error}). "
                f"Rebuilding an empty index."
            )

            self._backup(self.index_path, "corrupt")

            return self._new_index()

        if index.d != self.dimension:

            print(
                f"[RAG] Index dimension {index.d} does not match "
                f"the embedding dimension {self.dimension}. "
                f"The store must be re-indexed from scratch."
            )

            self._backup(self.index_path, "dimension-mismatch")

            self.documents = []

            return self._new_index()

        return index

    # -----------------------------------------------------

    def _enforce_alignment(self):
        """
        Guarantee documents[i] describes index row i.

        add() appends to both in lockstep, so when the counts
        differ the shorter one is authoritative and the common
        prefix is still trustworthy.
        """

        vector_count = int(self.index.ntotal)
        document_count = len(self.documents)

        if vector_count == document_count:
            return

        keep = min(vector_count, document_count)

        print(
            f"[RAG] Store is misaligned: {vector_count} vectors "
            f"vs {document_count} chunks. Truncating both to "
            f"{keep}."
        )

        self.documents = self.documents[:keep]

        if vector_count > keep:

            vectors = (
                self.index.reconstruct_n(0, keep)
                if keep
                else None
            )

            self.index = self._new_index()

            if keep:
                self.index.add(
                    np.ascontiguousarray(
                        vectors,
                        dtype=np.float32,
                    )
                )

        self._save_unlocked()

    # -----------------------------------------------------

    def _rebuild_path_index(self):
        """Rebuild the normalised path -> row indices map."""

        path_index: dict[str, list[int]] = {}

        for row, document in enumerate(self.documents):

            stored_path = document.get("file_path")

            if not stored_path:
                continue

            path_index.setdefault(
                normalize_path(stored_path),
                [],
            ).append(row)

        self._path_index = path_index

    # -----------------------------------------------------

    def _backup(self, path: Path, reason: str) -> None:
        """Copy a bad file aside so nothing is lost silently."""

        try:
            stamp = time.strftime("%Y%m%d-%H%M%S")

            destination = path.with_name(
                f"{path.name}.{reason}-{stamp}.bak"
            )

            shutil.copy2(path, destination)

            print(f"[RAG] Backed up {path.name} -> {destination.name}")

        except OSError as error:
            print(f"[RAG] Could not back up {path.name}: {error}")

    # =====================================================
    # SAVE
    # =====================================================

    def _save_unlocked(self):
        """
        Write both files atomically. Caller must hold the lock.

        Each file is written to a sibling temporary file and then
        os.replace()'d, which is atomic on the same filesystem.
        A reader therefore sees either the old file or the new
        one -- never a truncated one.
        """

        index_tmp = self.index_path.with_suffix(
            self.index_path.suffix + ".tmp"
        )

        metadata_tmp = self.metadata_path.with_suffix(
            self.metadata_path.suffix + ".tmp"
        )

        try:
            faiss.write_index(self.index, str(index_tmp))

            with open(
                metadata_tmp,
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(
                    self.documents,
                    file,
                    ensure_ascii=False,
                    indent=2,
                )
                file.flush()
                os.fsync(file.fileno())

            os.replace(index_tmp, self.index_path)
            os.replace(metadata_tmp, self.metadata_path)

        except Exception as error:

            print(f"[RAG] Failed to save vector store: {error}")

            for leftover in (index_tmp, metadata_tmp):
                try:
                    leftover.unlink(missing_ok=True)
                except OSError:
                    pass

            raise

    def save(self):
        """Flush the store to disk."""

        with self._lock:
            self._save_unlocked()

    # =====================================================
    # STATS
    # =====================================================

    def stats(self) -> dict:
        """Return a consistent snapshot of the store size."""

        with self._lock:
            return {
                "vectors": int(self.index.ntotal),
                "chunks": len(self.documents),
                "files": len(self._path_index),
            }

    # =====================================================
    # CHECK DOCUMENT
    # =====================================================

    def has_document(self, file_path: str) -> bool:
        """Check whether a file has any indexed chunks."""

        with self._lock:
            return normalize_path(file_path) in self._path_index

    def indexed_file_paths(self) -> list[str]:
        """Return every file path that has indexed chunks."""

        with self._lock:
            return list(self._path_index.keys())

    # =====================================================
    # GET DOCUMENT CHUNKS
    # =====================================================

    def get_documents_for_file(self, file_path: str) -> list[dict]:
        """
        Return all chunks belonging to a specific file, wrapped
        as {"metadata": ...} for callers.
        """

        with self._lock:

            rows = self._path_index.get(
                normalize_path(file_path),
                [],
            )

            return [
                {"metadata": self.documents[row]}
                for row in rows
                if 0 <= row < len(self.documents)
            ]

    # =====================================================
    # ADD
    # =====================================================

    def add(self, embedding, metadata, flush: bool = True):
        """
        Add one embedding + metadata.

        Pass flush=False when adding many chunks in a loop and
        call save() once at the end -- otherwise both files are
        rewritten on every single chunk.
        """

        self.add_many([embedding], [metadata], flush=flush)

    def add_many(
        self,
        embeddings,
        metadatas: list[dict],
        flush: bool = True,
    ) -> int:
        """Add a batch of embeddings + metadata in one write."""

        if len(embeddings) != len(metadatas):
            raise ValueError(
                "embeddings and metadatas must be the same length"
            )

        if not metadatas:
            return 0

        vectors = np.asarray(embeddings, dtype=np.float32)

        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)

        if vectors.shape[1] != self.dimension:
            raise ValueError(
                f"Expected {self.dimension}-dimensional embeddings, "
                f"got {vectors.shape[1]}"
            )

        vectors = np.ascontiguousarray(vectors)

        with self._lock:

            first_row = len(self.documents)

            self.index.add(vectors)

            for offset, metadata in enumerate(metadatas):

                self.documents.append(metadata)

                stored_path = metadata.get("file_path")

                if stored_path:
                    self._path_index.setdefault(
                        normalize_path(stored_path),
                        [],
                    ).append(first_row + offset)

            if flush:
                self._save_unlocked()

        return len(metadatas)

    # =====================================================
    # REMOVE DOCUMENT
    # =====================================================

    def remove_document(
        self,
        file_path: str,
        flush: bool = True,
    ) -> int:
        """
        Remove every chunk belonging to a file and rebuild the
        index. Returns the number of chunks removed.
        """

        target = normalize_path(file_path)

        with self._lock:

            rows_to_drop = set(
                self._path_index.get(target, [])
            )

            if not rows_to_drop:
                return 0

            keep_rows = [
                row
                for row in range(len(self.documents))
                if row not in rows_to_drop
            ]

            remaining_documents = [
                self.documents[row] for row in keep_rows
            ]

            # reconstruct_n once for the whole index is far
            # cheaper than reconstruct() per surviving row.
            if int(self.index.ntotal) >= len(self.documents):
                all_vectors = self.index.reconstruct_n(
                    0,
                    len(self.documents),
                )
            else:
                all_vectors = self.index.reconstruct_n(
                    0,
                    int(self.index.ntotal),
                )

                keep_rows = [
                    row
                    for row in keep_rows
                    if row < len(all_vectors)
                ]

                remaining_documents = [
                    self.documents[row] for row in keep_rows
                ]

            self.documents = remaining_documents
            self.index = self._new_index()

            if keep_rows:
                self.index.add(
                    np.ascontiguousarray(
                        all_vectors[keep_rows],
                        dtype=np.float32,
                    )
                )

            self._rebuild_path_index()

            if flush:
                self._save_unlocked()

            return len(rows_to_drop)

    # =====================================================
    # SEARCH
    # =====================================================

    def search(
        self,
        embedding,
        top_k: int = 5,
        file_path: str | None = None,
        min_score: float | None = None,
    ) -> list[dict]:
        """
        Search the store and return
        [{"score": float, "metadata": {...}}, ...].

        If file_path is given, only that file's chunks are
        considered. min_score, when set, drops weak matches.
        """

        if top_k <= 0:
            return []

        query_vector = np.asarray(
            embedding,
            dtype=np.float32,
        ).reshape(-1)

        if query_vector.shape[0] != self.dimension:
            print(
                f"[RAG] Query embedding has "
                f"{query_vector.shape[0]} dimensions, expected "
                f"{self.dimension}."
            )
            return []

        with self._lock:

            if self.index.ntotal == 0 or not self.documents:
                return []

            # Never read past either container -- a mismatch
            # used to raise IndexError on every query.
            usable_rows = min(
                int(self.index.ntotal),
                len(self.documents),
            )

            # ---------------------------------------------
            # FILE-SCOPED SEARCH
            # ---------------------------------------------

            if file_path:

                rows = [
                    row
                    for row in self._path_index.get(
                        normalize_path(file_path),
                        [],
                    )
                    if row < usable_rows
                ]

                if not rows:
                    return []

                vectors = np.vstack(
                    [
                        self.index.reconstruct(int(row))
                        for row in rows
                    ]
                )

                scores = vectors @ query_vector

                ranked = np.argsort(scores)[::-1][:top_k]

                results = [
                    {
                        "score": float(scores[position]),
                        "metadata": self.documents[
                            rows[int(position)]
                        ],
                    }
                    for position in ranked
                ]

            # ---------------------------------------------
            # GLOBAL SEARCH
            # ---------------------------------------------

            else:

                # Over-fetch a little so rows that fall outside
                # the usable range don't shrink the result set.
                fetch = min(
                    max(top_k * 2, top_k),
                    int(self.index.ntotal),
                )

                scores, indices = self.index.search(
                    np.ascontiguousarray(
                        query_vector.reshape(1, -1)
                    ),
                    fetch,
                )

                results = []

                for score, row in zip(scores[0], indices[0]):

                    row = int(row)

                    if row < 0 or row >= usable_rows:
                        continue

                    results.append(
                        {
                            "score": float(score),
                            "metadata": self.documents[row],
                        }
                    )

                    if len(results) >= top_k:
                        break

        if min_score is not None:
            results = [
                result
                for result in results
                if result["score"] >= min_score
            ]

        return results
