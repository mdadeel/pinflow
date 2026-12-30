import hmac

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from pinterest_automation.config.settings import settings


class APIKeyAuthMiddleware(BaseHTTPMiddleware):
    """Middleware to enforce API key authentication on all endpoints."""

    # Paths that don't require authentication
    EXEMPT_PATHS = {"/health", "/docs", "/openapi.json", "/redoc", "/media", "/ws", "/api/health"}

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip auth if no API key configured (dev mode)
        if not settings.api_key:
            return await call_next(request)

        # Skip auth for exempt paths
        path = request.url.path
        if path in self.EXEMPT_PATHS or any(path.startswith(p) for p in self.EXEMPT_PATHS):
            return await call_next(request)

        # Check API key in header. Return the 401 directly: an HTTPException
        # raised inside BaseHTTPMiddleware bypasses FastAPI's handlers and
        # reaches the client as a 500.
        api_key = request.headers.get("X-API-Key")
        if not api_key:
            return JSONResponse(
                {"detail": "Missing API key. Include X-API-Key header."},
                status_code=401,
            )

        if not hmac.compare_digest(api_key.encode(), settings.api_key.encode()):
            return JSONResponse({"detail": "Invalid API key."}, status_code=401)

        return await call_next(request)
