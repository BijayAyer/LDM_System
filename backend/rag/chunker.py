"""
chunker.py

Splits document text into overlapping chunks for embedding.
"""

from __future__ import annotations

# Break preferences, strongest first. Splitting mid-word (which
# the previous fixed-width slicer did on every boundary) produces
# chunks that start and end in the middle of a token, which
# measurably degrades embedding quality.
_BREAK_CHARS = ("\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " ")


def _find_break(text: str, start: int, end: int) -> int:
    """
    Find a natural break at or before `end`, within the last
    quarter of the window. Returns `end` if none is close enough.
    """

    window_start = max(
        start + 1,
        end - max(40, (end - start) // 4),
    )

    for marker in _BREAK_CHARS:

        position = text.rfind(marker, window_start, end)

        if position != -1:
            return position + len(marker)

    return end


def chunk_text(
    text: str,
    chunk_size: int = 800,
    overlap: int = 100,
) -> list[str]:
    """
    Split text into overlapping chunks, preferring paragraph,
    sentence and word boundaries over hard character cuts.

    Parameters
    ----------
    text : str
        Document text.
    chunk_size : int
        Maximum characters per chunk.
    overlap : int
        Number of overlapping characters between chunks.

    Returns
    -------
    list[str]
        Text chunks.
    """

    if not text or not text.strip():
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    if overlap < 0:
        raise ValueError("overlap must not be negative")

    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    text = text.strip()

    chunks: list[str] = []

    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(start + chunk_size, text_length)

        if end < text_length:
            end = _find_break(text, start, end)

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        # max(...) guards against a break point so early that the
        # window would not advance, which would loop forever.
        start = max(end - overlap, start + 1)

    return chunks
