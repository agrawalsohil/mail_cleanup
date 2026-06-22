"""Security middleware (story 11.1): response headers + a lightweight CSRF origin check.

Because auth is cookie-based, a cross-site POST could ride the user's session. Browsers
always send an ``Origin`` header on credentialed cross-origin requests, so we reject unsafe
methods whose Origin isn't our own. Requests with no Origin (same-origin navigations,
server-to-server, tests) are allowed.
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, allowed_origin: str):
        super().__init__(app)
        self.allowed_origin = allowed_origin

    async def dispatch(self, request: Request, call_next):
        if request.method in _UNSAFE:
            origin = request.headers.get("origin")
            if origin and origin != self.allowed_origin:
                return JSONResponse(
                    {"detail": "Cross-origin request blocked."}, status_code=403
                )
        response: Response = await call_next(request)
        for k, v in _SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        return response
