"""Turn unhandled exceptions into a JSON 500 that the browser can read.

Starlette handles uncaught exceptions in its outermost error middleware, outside
CORSMiddleware, so a crash used to reach the browser as `text/plain` without an
Access-Control-Allow-Origin header and the UI could only report "Failed to fetch".
This middleware is installed *inside* CORS: the 500 gets the CORS headers, a JSON
`detail` like every other API error, and no internal detail (the traceback goes to
the server log only).
"""
import logging

from starlette.responses import JSONResponse

logger = logging.getLogger("app.errors")


class UnhandledErrorMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("Unhandled error on %s %s", scope.get("method"), scope.get("path"))
            if response_started:
                raise
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
            await response(scope, receive, send)
