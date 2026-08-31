"""Rate limiting configuration and utilities for LDM System."""

from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request
from fastapi.responses import JSONResponse

from backend.utils import get_logger

logger = get_logger(__name__)

# Initialize limiter with key function to identify clients by IP
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["60/minute"],  # Default: 60 requests per minute
    storage_uri=None,  # Uses in-memory storage (for production, use Redis)
)


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    """Custom handler for rate limit exceeded responses."""
    logger.warning(
        f"Rate limit exceeded for {request.client.host} on {request.url.path}"
    )
    return JSONResponse(
        status_code=429,
        content={
            "success": False,
            "error": "Rate limit exceeded. Max 60 requests per minute.",
        },
    )


# Rate limit decorators for different endpoints
RATE_LIMITS = {
    "default": "60/minute",
    "search": "30/minute",
    "index": "10/minute",
    "rag": "20/minute",
    "chat": "15/minute",
    "strict": "5/minute",
}
