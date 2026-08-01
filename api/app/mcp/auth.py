import hmac

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings


def _configured_token() -> str:
    """Read through a function so a test can substitute a token without touching global settings."""
    return settings.mcp_token


class BearerToken:
    """Guard the mounted MCP app with a shared secret.

    Wraps the sub-app rather than adding middleware to the whole API: the REST routes are reached
    from the browser on the same origin and must not start demanding this header. An empty token
    leaves the endpoint open, which is the right local default and why the deploy has to set one.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        token = _configured_token()
        if scope["type"] != "http" or not token:
            await self.app(scope, receive, send)
            return
        presented = Headers(scope=scope).get("authorization", "")
        # Constant time, so a wrong token cannot be discovered a character at a time.
        if not hmac.compare_digest(presented, f"Bearer {token}"):
            await JSONResponse(
                {"detail": "unauthorized"},
                status_code=401,
            )(scope, receive, send)
            return
        await self.app(scope, receive, send)
