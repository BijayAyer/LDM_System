"""API Authentication module for LDM System."""

import os
from typing import Optional
from fastapi import Depends, HTTPException, status, Header
from functools import lru_cache

from backend.utils import get_logger

logger = get_logger(__name__)


class APIKeyHeader:
    """Custom header for API key authentication."""

    def __init__(self, name: str = "X-API-Key"):
        self.name = name

    def __call__(self, header_value: Optional[str] = Header(None)) -> str:
        if header_value is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing API key",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return header_value


@lru_cache(maxsize=1)
def get_api_key() -> str:
    """Get API key from environment."""
    key = os.getenv("API_KEY")
    if not key:
        logger.warning("API_KEY not set in environment. Authentication will fail.")
        return ""
    return key


async def verify_api_key(api_key: str = Depends(APIKeyHeader())) -> str:
    """
    Verify API key from request header.

    Args:
        api_key: API key from X-API-Key header

    Returns:
        The verified API key

    Raises:
        HTTPException: If API key is invalid or missing
    """
    expected_key = get_api_key()

    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication not configured",
        )

    if api_key != expected_key:
        logger.warning(f"Invalid API key attempt from request")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    return api_key


# Optional: For endpoints that don't require auth
async def optional_api_key(
    api_key: Optional[str] = Header(None),
) -> Optional[str]:
    """Optionally verify API key if provided."""
    if api_key is None:
        return None

    expected_key = get_api_key()
    if not expected_key or api_key != expected_key:
        logger.warning("Invalid API key in optional verification")
        return None

    return api_key
