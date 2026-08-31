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


# ============================================================
# VALIDATE CONFIGURATION
# ============================================================

def _validate_env_config():
    """Validate that required environment variables are set."""
    required_vars = {
        "LM_STUDIO_API_KEY": os.getenv("LM_STUDIO_API_KEY"),
        "LM_STUDIO_BASE_URL": os.getenv("LM_STUDIO_BASE_URL"),
        "MODEL_NAME": os.getenv("MODEL_NAME"),
    }

    missing = [k for k, v in required_vars.items() if not v]

    if missing:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing)}. "
            f"Please check your .env file."
        )


try:
    _validate_env_config()
except ValueError as e:
    print(f"[LDM AGENT] Configuration Error: {e}")
    raise


# ============================================================
# CREATE LM STUDIO MODEL
# ============================================================

model = OpenAIModel(
    client_args={
        "api_key": os.getenv("LM_STUDIO_API_KEY"),
        "base_url": os.getenv("LM_STUDIO_BASE_URL"),
    },

    model_id=os.getenv("MODEL_NAME"),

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