"""
A route class for a small write: it stops reading a body over the router's limit, and
answers a bad one without echoing it (or logging it).
"""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.requests import ClientDisconnect


def bounded_route(max_bytes: int, bad_body: str) -> type[APIRoute]:
    """`route_class` for a router: `bad_body` is the whole 422 answer to an invalid body."""

    class _BoundedRoute(APIRoute):
        def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
            handler = super().get_route_handler()

            async def bounded(request: Request) -> Response:
                body = bytearray()
                try:
                    async for chunk in request.stream():
                        body += chunk
                        if len(body) > max_bytes:
                            return JSONResponse(
                                {"detail": "The request body is too large"},
                                status.HTTP_413_CONTENT_TOO_LARGE,
                            )
                except ClientDisconnect:  # gone mid-body: not an error of ours
                    return JSONResponse(
                        {"detail": "The request body didn't arrive"}, status.HTTP_400_BAD_REQUEST
                    )
                request._body = bytes(body)  # the stream is read once: keep it for the handler
                try:
                    return await handler(request)
                except RequestValidationError:
                    return JSONResponse({"detail": bad_body}, status.HTTP_422_UNPROCESSABLE_CONTENT)

            return bounded

    return _BoundedRoute
