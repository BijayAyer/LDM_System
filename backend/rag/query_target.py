"""
query_target.py

Detects when a question explicitly names an indexed document, so
/rag/ask can search inside that file instead of relying on a
generic top-k search over every chunk in the store.

Why this is its own module: the detection used to be a single
greedy regex in main.py,

    ([\\w\\-. ()]+\\.(?:pdf|docx|doc|txt|md))

whose character class contains a space, so it matched from the
beginning of the sentence -- "give me the details of NID.pdf"
captured the entire phrase, which of course matched no indexed
basename, so the file-scoped path silently never ran. Filenames
really can contain spaces ("report v2.docx"), so the fix is to
generate candidates longest-first and let the store decide which
one exists.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable


# Only extensions the RAG pipeline actually indexes. Matching any
# short extension also caught things like "3.14", sending numeric
# questions down a pointless file-scoped search.
INDEXED_EXTENSIONS = ("pdf", "docx", "doc", "txt", "md")

# At most this many space-separated words before the extension are
# considered part of the filename.
MAX_NAME_WORDS = 5

FILENAME_IN_QUERY = re.compile(
    r"(?<![\w.\-])"
    r"((?:[\w\-.()]+ ){0,%d}[\w\-.()]*\.(?:%s))"
    r"(?![\w])"
    % (MAX_NAME_WORDS - 1, "|".join(INDEXED_EXTENSIONS)),
    re.IGNORECASE,
)


def filename_candidates(query: str) -> list[str]:
    """
    Return possible filenames mentioned in ``query``, longest
    first.

    "open report v2.docx"            -> ["report v2.docx", "v2.docx"]
    "give me the details of NID.pdf" -> [..., "of NID.pdf", "NID.pdf"]
    "what is 3.14 used for"          -> []
    """

    if not query:
        return []

    match = FILENAME_IN_QUERY.search(query)

    if not match:
        return []

    words = match.group(1).strip().split(" ")

    candidates = [
        " ".join(words[position:])
        for position in range(len(words))
    ]

    return [candidate for candidate in candidates if candidate]


def resolve_target_file(
    query: str,
    lookup: Callable[[str], str | None],
) -> str | None:
    """
    Resolve the first candidate filename that ``lookup`` knows
    about. ``lookup`` is normally RAGService.find_indexed_file.
    """

    for candidate in filename_candidates(query):

        resolved = lookup(candidate)

        if resolved:
            return resolved

    return None


def mentioned_filenames(query: str) -> Iterable[str]:
    """Every distinct filename-looking token in the query."""

    seen: set[str] = set()

    for match in FILENAME_IN_QUERY.finditer(query or ""):

        name = match.group(1).strip().split(" ")[-1]

        if name and name.lower() not in seen:
            seen.add(name.lower())
            yield name
