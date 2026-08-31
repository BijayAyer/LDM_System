"""
conversation_service.py
------------------------
Lightweight, in-memory conversation history for RAG Search
follow-up questions (e.g. "what about its pricing?" after
"what does this project do?").

DESIGN NOTES:

- In-memory, not persisted to SQLite or disk. This is a local,
  single-user desktop app -- history resetting on backend
  restart is an acceptable tradeoff for staying simple.

- Capped at MAX_MESSAGES per conversation. Every extra turn
  sent back to the LLM on each request costs latency and
  tokens, so history is deliberately kept short rather than
  growing without bound across a long session.

- Conversations are identified by a client-supplied
  conversation_id (the Flutter app generates one per RAG
  Search session and can reset it via /rag/ask/reset).
"""

import threading

# Keep only the last few exchanges. This bounds both the
# memory footprint here and the tokens sent to the model on
# every subsequent request.
MAX_MESSAGES = 8

_lock = threading.Lock()
_conversations: dict[str, list[dict]] = {}


def get_history(conversation_id: str) -> list[dict]:
    """
    Return a copy of the stored history for a conversation.
    """

    with _lock:
        return list(
            _conversations.get(conversation_id, [])
        )


def append_turn(
    conversation_id: str,
    role: str,
    content: str,
) -> None:
    """
    Append one turn (role: "user" or "assistant") to a
    conversation's history, trimming to MAX_MESSAGES.
    """

    if not content:
        return

    with _lock:

        history = _conversations.setdefault(
            conversation_id,
            [],
        )

        history.append(
            {
                "role": role,
                "content": content,
            }
        )

        if len(history) > MAX_MESSAGES:

            del history[: len(history) - MAX_MESSAGES]


def clear_history(conversation_id: str) -> bool:
    """
    Clear a conversation's history (used by the "New
    conversation" action). Returns True if there was
    anything to clear.
    """

    with _lock:

        if conversation_id in _conversations:

            del _conversations[conversation_id]

            return True

        return False