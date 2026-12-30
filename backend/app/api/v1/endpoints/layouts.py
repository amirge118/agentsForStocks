"""
Saved layout of the regular stock page (ADR-0001 §2), the same for every symbol:
  GET    /layouts/stock — the blocks on the page, in order
  PUT    /layouts/stock — replace the whole list (last write wins)
  DELETE /layouts/stock — back to the default
"""

import logging
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import ClientDisconnect

from app.api.deps import get_session
from app.domain.inventory.layout import STOCK_PAGE, Layout, read_layout, write_error
from app.repositories.page_layouts import PageLayoutRepository
from app.schemas.api import ErrorOut, LayoutOut, LayoutUpdate

logger = logging.getLogger(__name__)

# 100 ids of 64 characters are under 7 KB
MAX_BODY_BYTES = 16 * 1024
_BAD_BODY = "Expected {blocks: [...]}: at most 100 block ids of at most 64 characters"


class _BoundedRoute(APIRoute):
    """Stops reading a body over the limit, and answers a bad one without echoing it."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            body = bytearray()
            try:
                async for chunk in request.stream():
                    body += chunk
                    if len(body) > MAX_BODY_BYTES:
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
                return JSONResponse({"detail": _BAD_BODY}, status.HTTP_422_UNPROCESSABLE_CONTENT)

        return bounded


router = APIRouter(prefix="/layouts", tags=["layouts"], route_class=_BoundedRoute)


async def stock_layout(session: AsyncSession) -> Layout:
    layout = read_layout(await PageLayoutRepository(session).blocks(STOCK_PAGE))
    if layout.skipped:
        logger.warning("Saved layout: unknown block ids skipped", extra={"ids": layout.skipped})
    return layout


@router.get("/stock", response_model=LayoutOut)
async def get_stock_layout(session: AsyncSession = Depends(get_session)) -> LayoutOut:
    return LayoutOut.model_validate(await stock_layout(session))


@router.put(
    "/stock",
    response_model=LayoutOut,
    responses={
        400: {"model": ErrorOut, "description": "The body didn't arrive, or isn't readable"},
        413: {"model": ErrorOut, "description": "The body is over 16 KB"},
        422: {"model": ErrorOut, "description": "The layout can't be saved"},
    },
)
async def save_stock_layout(
    body: LayoutUpdate, session: AsyncSession = Depends(get_session)
) -> LayoutOut:
    if problem := write_error(body.blocks):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    await PageLayoutRepository(session).save(STOCK_PAGE, body.blocks)
    await session.commit()
    return LayoutOut(blocks=body.blocks, is_default=False)


@router.delete("/stock", status_code=status.HTTP_204_NO_CONTENT)
async def reset_stock_layout(session: AsyncSession = Depends(get_session)) -> Response:
    await PageLayoutRepository(session).delete(STOCK_PAGE)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
