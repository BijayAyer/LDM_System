"""
llm_config.py
--------------
Unified LLM Provider Configuration for LDM System.

Supports:
1. OpenAI Cloud API (if OPENAI_API_KEY is set)
2. Groq Cloud API (if GROQ_API_KEY is set)
3. Custom Remote Server / vLLM / Hosted Ollama (if LLM_BASE_URL is set)
4. Local LM Studio (fallback for offline development)
"""

import os
from typing import Dict, Any


def get_llm_provider_config() -> Dict[str, Any]:
    """
    Returns active LLM provider configuration.
    Determines whether to use cloud API (OpenAI/Groq/Remote) or local LM Studio.
    """
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    custom_url = os.getenv("LLM_BASE_URL", "").strip()
    custom_key = os.getenv("LLM_API_KEY", "").strip()

    lm_studio_url = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1").strip()
    lm_studio_key = os.getenv("LM_STUDIO_API_KEY", "lm-studio").strip()
    configured_model = os.getenv("MODEL_NAME", "").strip()

    # 1. Cloud Provider: OpenAI
    if openai_key:
        return {
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "api_key": openai_key,
            "model_name": configured_model or "gpt-4o-mini",
            "is_cloud": True,
        }

    # 2. Cloud Provider: Groq
    if groq_key:
        return {
            "provider": "groq",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key": groq_key,
            "model_name": configured_model or "llama-3.3-70b-versatile",
            "is_cloud": True,
        }

    # 3. Custom Remote Server (e.g. vLLM or Hosted Inference Server)
    if custom_url:
        return {
            "provider": "custom_remote",
            "base_url": custom_url,
            "api_key": custom_key or "remote-llm-token",
            "model_name": configured_model or "default-model",
            "is_cloud": True,
        }

    # 4. Local LM Studio / Offline Mode
    return {
        "provider": "lm_studio_local",
        "base_url": lm_studio_url,
        "api_key": lm_studio_key,
        "model_name": configured_model or "qwen2.5-coder-7b-instruct",
        "is_cloud": False,
    }
