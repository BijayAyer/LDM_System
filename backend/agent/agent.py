import os

from dotenv import load_dotenv

from strands import Agent
from strands.models.openai import OpenAIModel

from backend.agent.prompt import SYSTEM_PROMPT

from backend.agent.tools import (
    scan_directory_tool,
    count_files_tool,
    index_directory_tool,
    search_files_by_name_tool,
    search_files_by_extension_tool,
    search_folders_by_name_tool,
    search_exact_file_tool,
    open_file_tool,
    open_folder_tool,
    delete_file_tool,
    rename_file_tool,
    move_file_tool,
    copy_file_tool,
    create_folder_tool,
    delete_folder_tool,
    read_pdf_tool,
    read_docx_tool,
    read_text_file_tool,
    semantic_search_tool,
    index_documents_for_rag_tool,
    find_duplicate_files_tool,
    sync_file_to_rag_tool,
    delete_duplicate_files_tool,
    sync_directory_tool,
)


# ============================================================
# LOAD ENVIRONMENT VARIABLES
# ============================================================

load_dotenv()


from backend.utils.llm_config import get_llm_provider_config

_llm_config = get_llm_provider_config()

# ============================================================
# CREATE OPENAI-COMPATIBLE MODEL (Cloud or Local LM Studio)
# ============================================================

model = OpenAIModel(
    client_args={
        "api_key": _llm_config["api_key"],
        "base_url": _llm_config["base_url"],
    },
    model_id=_llm_config["model_name"],
    params={
        "temperature": 0.2,
        "max_tokens": 2048,
    },
)


# ============================================================
# AGENT TOOLS
# ============================================================

AGENT_TOOLS = [
    scan_directory_tool,
    count_files_tool,
    index_directory_tool,

    search_files_by_name_tool,
    search_files_by_extension_tool,
    search_folders_by_name_tool,
    search_exact_file_tool,

    open_file_tool,
    open_folder_tool,

    delete_file_tool,
    rename_file_tool,
    move_file_tool,
    copy_file_tool,

    create_folder_tool,
    delete_folder_tool,

    read_pdf_tool,
    read_docx_tool,
    read_text_file_tool,

    semantic_search_tool,
    index_documents_for_rag_tool,
    sync_file_to_rag_tool,

    find_duplicate_files_tool,
    delete_duplicate_files_tool,

    sync_directory_tool,
]


# ============================================================
# CREATE A FRESH AGENT
# ============================================================

def create_agent() -> Agent:
    """
    Create a new Strands Agent.

    A new agent is created for every user request so that
    previous conversation/tool results cannot accumulate
    and overflow the Qwen context window.
    """

    return Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=AGENT_TOOLS,
    )


# ============================================================
# ASK AGENT
# ============================================================

def ask_agent(user_message: str) -> str:
    """
    Send a message to a fresh Strands Agent.

    A fresh agent is intentionally created for every request
    to prevent conversation history from growing indefinitely.
    """

    agent = create_agent()

    response = agent(user_message)

    return response.message