"""
conversation_service.py - Enhanced with SQLite persistence
------------------------------------------------------------
Conversation history for RAG Search follow-up questions with
optional persistence to SQLite for multi-session continuity.

DESIGN NOTES:

- Hybrid in-memory + SQLite persistence. Recent conversations
  stay in memory for speed; older conversations are persisted.

- Capped at MAX_MESSAGES per conversation to bound memory,
  latency, and token usage.

- Conversations identified by client-supplied conversation_id.
  Flutter app generates one per RAG Search session and can
  reset via /rag/ask/reset.

- SQLite persistence allows history recovery across server
  restarts and multi-device access patterns.
"""

import threading
import json
from datetime import datetime
from typing import Optional

# Keep only the last few exchanges in memory
MAX_MESSAGES = 8

# Lock for thread-safe access
_lock = threading.Lock()

# In-memory conversation cache
_conversations: dict[str, list[dict]] = {}

from backend.database.database import get_connection


def _init_conversations_table():
    """Create conversations table if it doesn't exist."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                turns TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()

    except Exception:
        # Table may already exist, silently fail
        pass
    finally:
        if conn:
            conn.close()


def _load_from_db(conversation_id: str) -> Optional[list[dict]]:
    """Load conversation history from SQLite."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT turns FROM conversations WHERE id = ?",
            (conversation_id,)
        )

        row = cursor.fetchone()
        if row:
            return json.loads(row[0])

        return None

    except Exception:
        return None
    finally:
        if conn:
            conn.close()


def _save_to_db(conversation_id: str, turns: list[dict]) -> None:
    """Save conversation history to SQLite."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()

        turns_json = json.dumps(turns)

        cursor.execute("""
            INSERT INTO conversations (id, turns, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                turns = excluded.turns,
                updated_at = CURRENT_TIMESTAMP
        """, (conversation_id, turns_json))

        conn.commit()

    except Exception:
        # Silently fail if persistence fails
        pass
    finally:
        if conn:
            conn.close()


def get_history(conversation_id: str) -> list[dict]:
    """
    Return a copy of the stored history for a conversation.
    Tries memory first, then SQLite.
    """

    with _lock:
        # Check in-memory cache first
        if conversation_id in _conversations:
            return list(_conversations[conversation_id])

        # Try to load from SQLite
        history = _load_from_db(conversation_id)
        if history:
            _conversations[conversation_id] = history
            return list(history)

        return []


def append_turn(
    conversation_id: str,
    role: str,
    content: str,
) -> None:
    """
    Append one turn (role: "user" or "assistant") to a
    conversation's history, trimming to MAX_MESSAGES, and
    persist to SQLite.
    """

    if not content:
        return

    with _lock:
        # Initialize if needed
        if conversation_id not in _conversations:
            history = _load_from_db(conversation_id)
            if history is None:
                history = []
            _conversations[conversation_id] = history
        else:
            history = _conversations[conversation_id]

        # Append new turn
        history.append({
            "role": role,
            "content": content,
        })

        # Trim to MAX_MESSAGES
        if len(history) > MAX_MESSAGES:
            del history[: len(history) - MAX_MESSAGES]

        # Persist to SQLite
        _save_to_db(conversation_id, history)


def clear_history(conversation_id: str) -> bool:
    """
    Clear a conversation's history (used by "New conversation"
    action). Returns True if there was anything to clear.
    """

    with _lock:
        # Clear from memory
        had_memory = conversation_id in _conversations
        if had_memory:
            del _conversations[conversation_id]

        # Clear from SQLite
        conn = None
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM conversations WHERE id = ?",
                (conversation_id,)
            )
            conn.commit()
            return True

        except Exception:
            return had_memory
        finally:
            if conn:
                conn.close()


# Initialize conversations table on module import
_init_conversations_table()

