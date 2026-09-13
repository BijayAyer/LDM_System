import os
import sys
import secrets
from typing import Optional
from fastapi import Depends, HTTPException, status, Header
from functools import lru_cache

from backend.utils import get_logger

logger = get_logger(__name__)


def is_auth_required() -> bool:
    """
    Check if authentication is strictly enforced.
    Enforced when REQUIRE_AUTH=true or ENVIRONMENT=production.
    In local development, defaults to False so local GUI clients work out-of-the-box.
    """
    req_env = os.getenv("REQUIRE_AUTH", "").strip().lower()
    if req_env in ("true", "1", "yes"):
        return True
    if req_env in ("false", "0", "no"):
        return False
    if os.getenv("ENVIRONMENT", "").strip().lower() == "production":
        return True
    return False




class APIKeyHeader:
    """Custom header for API key authentication."""

    def __init__(self, name: str = "X-API-Key"):
        self.name = name

    def __call__(self, header_value: Optional[str] = Header(None)) -> Optional[str]:
        if not is_auth_required():
            return header_value

        if header_value is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing API key",
                headers={"WWW-Authenticate": "ApiKey"},
            )
        return header_value


@lru_cache(maxsize=1)
def get_api_key() -> str:
    """Get API key from environment."""
    key = os.getenv("API_KEY", "").strip()
    if not key and is_auth_required():
        logger.warning("API_KEY not set in environment. Authentication will fail.")
    return key


async def verify_api_key(api_key: Optional[str] = Depends(APIKeyHeader())) -> Optional[str]:
    """
    Verify API key from request header using constant-time comparison.

    Args:
        api_key: API key from X-API-Key header

    Returns:
        The verified API key (or None if auth is not required)

    Raises:
        HTTPException: If API key is invalid or missing when required
    """
    if not is_auth_required():
        return api_key

    expected_key = get_api_key()

    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication not configured",
        )

    if not api_key or not secrets.compare_digest(api_key, expected_key):
        logger.warning("Invalid API key attempt from request")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    return api_key


async def optional_api_key(
    api_key: Optional[str] = Header(None),
) -> Optional[str]:
    """Optionally verify API key if provided."""
    if api_key is None:
        return None

    expected_key = get_api_key()
    if not expected_key or not secrets.compare_digest(api_key, expected_key):
        logger.warning("Invalid API key in optional verification")
        return None

    return api_key

