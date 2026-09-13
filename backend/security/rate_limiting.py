import os
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request
from fastapi.responses import JSONResponse

from backend.utils import get_logger

logger = get_logger(__name__)

# Check for Redis URL in environment for distributed rate limiting
_redis_url = os.getenv("REDIS_URL", "").strip()
_storage_uri = _redis_url if _redis_url else "memory://"

# Initialize limiter with key function to identify clients by IP
try:
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["60/minute"],  # Default: 60 requests per minute
        storage_uri=_storage_uri,
    )
    if _redis_url:
        logger.info(f"Rate limiting configured with Redis storage: {_redis_url}")
except Exception as e:
    logger.warning(f"Failed to connect rate limiter to Redis ({e}). Falling back to in-memory.")
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["60/minute"],
        storage_uri="memory://",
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
