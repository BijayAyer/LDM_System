"""
qa_service.py

Generates grounded answers from retrieved RAG context and
deterministically adds source citations.

Configuration notes:

The LM Studio settings are read from .env. This module used to
look for LM_STUDIO_API_BASE_URL and LM_STUDIO_MODEL_NAME, which
are NOT the names .env actually defines (LM_STUDIO_BASE_URL and
MODEL_NAME). Both spellings are accepted now, because the silent
fallback to a hard-coded model id meant every request was sent
with the wrong model name -- LM Studio answered 404
model_not_found, the exception was swallowed, and the user saw
"I couldn't generate an answer from the indexed documents" for
every question even though retrieval was working fine.

The configured model is also verified against /v1/models on
first use, so a mismatch between .env and whatever model is
actually loaded in LM Studio self-corrects instead of failing
every request.
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


# =========================================================
# ENVIRONMENT
# =========================================================

# Loaded from the repository root explicitly: relying on
# another module having called load_dotenv() first, or on the
# process happening to start in the right directory, is what
# made this configuration silently wrong.
_PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(_PROJECT_ROOT / ".env")
load_dotenv()


def _env(*names: str, default: str = "") -> str:
    """Return the first environment variable that is set."""

    for name in names:
        value = os.getenv(name)

        if value and value.strip():
            return value.strip()

    return default


from backend.utils.llm_config import get_llm_provider_config

_llm_config = get_llm_provider_config()

BASE_URL = _llm_config["base_url"]
API_KEY = _llm_config["api_key"]
CONFIGURED_MODEL = _llm_config["model_name"]
MODEL_NAME = CONFIGURED_MODEL

REQUEST_TIMEOUT_SECONDS = float(
    os.getenv("LM_STUDIO_TIMEOUT", "180")
)

client = OpenAI(
    api_key=API_KEY,
    base_url=BASE_URL,
    timeout=REQUEST_TIMEOUT_SECONDS,
    max_retries=1,
)


# =========================================================
# MODEL RESOLUTION
# =========================================================

_model_lock = threading.Lock()
_resolved_model: str | None = None


from backend.utils import get_logger

logger = get_logger(__name__)


def available_models() -> list[str]:
    """List the model ids LM Studio currently exposes."""

    try:
        return [model.id for model in client.models.list().data]
    except Exception as error:
        logger.warning(f"Could not list LM Studio models at {BASE_URL}: {error}")
        return []


def resolve_model(force: bool = False) -> str:
    """
    Return a model id that LM Studio will actually accept.

    Prefers the configured name, then a loose match on it, then
    the first loaded model. Falls back to the configured name so
    the caller still gets a real error rather than nothing.
    """

    global _resolved_model

    with _model_lock:

        if _resolved_model and not force:
            return _resolved_model

        if _llm_config.get("is_cloud"):
            _resolved_model = CONFIGURED_MODEL
            return CONFIGURED_MODEL

        models = available_models()

        if not models:
            # LM Studio unreachable or no model loaded -- don't
            # cache, so the next request retries.
            return CONFIGURED_MODEL

        chosen = CONFIGURED_MODEL

        if CONFIGURED_MODEL not in models:

            wanted = CONFIGURED_MODEL.lower()

            loose = [
                model
                for model in models
                if wanted in model.lower()
                or model.lower() in wanted
            ]

            chosen = loose[0] if loose else models[0]

            print(
                f"[RAG QA] Model '{CONFIGURED_MODEL}' is not "
                f"loaded in LM Studio. Using '{chosen}' instead. "
                f"Available: {models}"
            )

        _resolved_model = chosen

        return chosen


# =========================================================
# GROUNDED ANSWER SYSTEM PROMPT
# =========================================================

NO_ANSWER = (
    "I couldn't find enough information in the indexed documents."
)

SYSTEM_PROMPT = f"""
You are a grounded document question-answering assistant.

Your ONLY source of factual information is the document context
provided in the user's current message.

STRICT RULES:

1. Use ONLY the provided document context for facts.

2. Never use outside knowledge.

3. Never invent facts.

4. Never guess or infer information that is not supported by
   the provided context.

5. Answer the user's question directly and concisely, using
   whatever relevant information the context does contain. Give
   a partial answer rather than no answer.

6. Only if the context contains nothing at all related to the
   question, respond EXACTLY with:

"{NO_ANSWER}"

7. The extracted document text may be imperfect -- it can
   contain extra spaces between letters, broken line breaks, or
   OCR noise. Read through those artefacts instead of treating
   the passage as unreadable.

8. Do not mention information that is unrelated to the question.

9. Do not create source citations, do not invent filenames, and
   do not add a "Source:" or "Sources:" section. The application
   adds citations separately.

10. Prior conversation turns, if shown, may ONLY be used to
    understand what the user is referring to (for example
    pronouns like "it" or "that", or follow-up questions).
    Every factual claim in your answer must still come from the
    document context provided in THIS message, never from a
    prior answer.

11. Do not show your reasoning. Reply with the answer only.
"""


# =========================================================
# CONVERSATION HISTORY TRIMMING
# =========================================================

# Keep this small on purpose: every extra turn sent to the model
# costs latency and tokens on every subsequent request. A few
# recent exchanges are enough to resolve follow-up references.
MAX_HISTORY_MESSAGES = 6


def _trim_history(history: list | None) -> list:
    if not history:
        return []

    trimmed = [
        {
            "role": turn.get("role"),
            "content": turn.get("content", ""),
        }
        for turn in history
        if turn.get("role") in ("user", "assistant")
        and turn.get("content")
    ]

    return trimmed[-MAX_HISTORY_MESSAGES:]


# =========================================================
# RESPONSE CLEANUP
# =========================================================

# Qwen3 and other reasoning-tuned models emit their chain of
# thought inside <think>...</think>. Left in place it ends up
# rendered as the answer in the Flutter UI.
_THINK_BLOCK = re.compile(
    r"<(think|thinking|reasoning)>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)

_UNCLOSED_THINK = re.compile(
    r"<(think|thinking|reasoning)>.*\Z",
    re.IGNORECASE | re.DOTALL,
)

_TRAILING_SOURCES = re.compile(
    r"\n+\s*\**\s*sources?\s*:?\**\s*.*\Z",
    re.IGNORECASE | re.DOTALL,
)


def _clean_answer(text: str) -> str:
    """Strip reasoning blocks and model-invented citations."""

    if not text:
        return ""

    text = _THINK_BLOCK.sub("", text)
    text = _UNCLOSED_THINK.sub("", text)

    # Only drop a trailing "Sources:" block if doing so leaves an
    # actual answer behind -- otherwise a question genuinely
    # about sources would be blanked out.
    without_sources = _TRAILING_SOURCES.sub("", text).strip()

    if without_sources:
        text = without_sources

    return text.strip().strip('"').strip()


# =========================================================
# CONTEXT BUILDING
# =========================================================

# Guard against sending a huge prompt to a local model, which is
# slow and can silently exceed the context window (the model then
# returns nothing, which used to surface as a generic failure).
MAX_CONTEXT_CHARS = 12_000


def build_context(results: list) -> tuple[str, list[str]]:
    """
    Turn retrieved chunks into a prompt context block plus the
    ordered list of unique source filenames.
    """

    context_parts: list[str] = []
    source_files: list[str] = []
    seen_chunks: set[tuple[str, str]] = set()
    total_chars = 0

    for result in results or []:

        metadata = result.get("metadata") or {}

        file_path = metadata.get("file_path")
        text = (metadata.get("text") or "").strip()

        # Ignore malformed RAG records.
        if not file_path or not text:
            continue

        # Skip exact-duplicate chunks (the overlapping chunker
        # can return the same passage twice) to avoid wasting
        # context tokens.
        chunk_key = (file_path, text)

        if chunk_key in seen_chunks:
            continue

        seen_chunks.add(chunk_key)

        filename = os.path.basename(file_path)

        block = (
            f"SOURCE {len(context_parts) + 1}\n"
            f"FILE: {filename}\n\n"
            f"CONTENT:\n{text}\n"
        )

        # Check the budget BEFORE recording the citation: a file
        # whose content got dropped here must not be cited as a
        # source for the answer.
        if (
            context_parts
            and total_chars + len(block) > MAX_CONTEXT_CHARS
        ):
            break

        if filename not in source_files:
            source_files.append(filename)

        context_parts.append(block)
        total_chars += len(block)

    return "\n\n".join(context_parts), source_files


# =========================================================
# GROUNDED ANSWER GENERATION
# =========================================================

def answer_from_context(
    question: str,
    results: list,
    history: list | None = None,
) -> tuple[str, list[str]]:
    """
    Generate a grounded answer using retrieved RAG chunks, with
    optional recent conversation history for follow-up questions.

    Source citations are computed deterministically from the
    actual retrieved file paths -- the model never sees or
    produces them, so they can't be invented.

    Returns:
        (answer_text, source_filenames)
    """

    if not results:
        return (NO_ANSWER, [])

    context, source_files = build_context(results)

    if not context:
        return (NO_ANSWER, [])

    user_prompt = f"""
Question:
{question}

Retrieved document context:
{context}

Answer the question using ONLY the retrieved document context.

Do not use outside knowledge.
Do not guess.
Do not invent missing information.

If the context contains nothing related to the question, respond
exactly:

"{NO_ANSWER}"

Return only the answer. Do not include source citations.
"""

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *_trim_history(history),
        {"role": "user", "content": user_prompt},
    ]

    model = resolve_model()

    try:
        answer = _complete(model, messages)

    except Exception as error:

        # The bare `except Exception: pass` that used to be here
        # is what made this bug so hard to see: the real cause
        # (wrong model name, LM Studio not running, context
        # overflow) never reached the logs or the UI.
        detail = _describe_error(error)

        print(
            f"[RAG QA] Generation failed "
            f"(model='{model}', base_url='{BASE_URL}'): "
            f"{type(error).__name__}: {error}"
        )

        # A stale cached model id is the most likely recoverable
        # cause -- re-resolve and try once more.
        retry_model = resolve_model(force=True)

        if retry_model != model:

            try:
                answer = _complete(retry_model, messages)

                return (
                    _clean_answer(answer) or NO_ANSWER,
                    source_files,
                )

            except Exception as retry_error:

                print(
                    f"[RAG QA] Retry with '{retry_model}' also "
                    f"failed: {retry_error}"
                )

                detail = _describe_error(retry_error)

        return (
            f"I couldn't generate an answer because the local "
            f"language model could not be reached. {detail}",
            source_files,
        )

    cleaned = _clean_answer(answer)

    if not cleaned:
        return (NO_ANSWER, source_files)

    return (cleaned, source_files)


def _complete(model: str, messages: list) -> str:
    """Single chat completion call against LM Studio."""

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.1,
        max_tokens=1024,
    )

    if not response.choices:
        raise RuntimeError(
            "LM Studio returned no completion choices"
        )

    return response.choices[0].message.content or ""


def _describe_error(error: Exception) -> str:
    """Turn an SDK exception into an actionable one-liner."""

    text = str(error).lower()

    if (
        "connection" in text
        or "refused" in text
        or "timed out" in text
        or "timeout" in text
    ):
        return (
            f"Check that LM Studio is running with its local "
            f"server started at {BASE_URL}."
        )

    if "model" in text and (
        "not found" in text or "404" in text
    ):
        models = available_models()

        return (
            f"LM Studio does not have '{CONFIGURED_MODEL}' "
            f"loaded. Currently loaded: "
            f"{models or 'none'}. Update MODEL_NAME in .env."
        )

    if "context" in text or "token" in text:
        return (
            "The prompt exceeded the model's context window. "
            "Lower top_k or MAX_CONTEXT_CHARS."
        )

    return f"{type(error).__name__}: {error}"


# =========================================================
# HEALTH CHECK
# =========================================================

def health() -> dict:
    """Report whether the local LLM is usable."""

    models = available_models()

    return {
        "base_url": BASE_URL,
        "configured_model": CONFIGURED_MODEL,
        "available_models": models,
        "resolved_model": resolve_model() if models else None,
        "reachable": bool(models),
    }
