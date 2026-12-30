"""
The sector and niche of each watched stock, with the user's correction (ADR-0001 §3):
  GET    /classifications                  — every watched stock, and the list of sectors
  PUT    /symbols/{symbol}/classification  — replace the stock's correction
  DELETE /symbols/{symbol}/classification  — back to the provider's label

Display only: nothing that analyses a stock reads a correction. Neither the symbol nor
what the user wrote goes into a log line, also when a write fails.
"""

import logging
from collections.abc import Awaitable

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.bounded import bounded_route
from app.api.deps import get_session, symbol_param
from app.domain.classification import (
    SECTOR_LABELS,
    Classification,
    Correction,
    classify,
    niche_error,
)
from app.repositories.agent_results import AgentResultRepository
from app.repositories.symbol_classifications import SymbolClassificationRepository
from app.repositories.watchlist import WatchlistRepository
from app.schemas.api import (
    ClassificationOut,
    ClassificationsOut,
    ClassificationUpdate,
    ErrorOut,
    SectorOut,
)

logger = logging.getLogger(__name__)

# A niche of 40 characters is under 500 bytes, escaped or not
MAX_BODY_BYTES = 4 * 1024
_BAD_BODY = "Expected {sector, niche}: sector is one of the 11 keys or null, niche a string or null"
_ONE = "/symbols/{symbol}/classification"
_WRITE_ERRORS: dict[int | str, dict] = {
    404: {"model": ErrorOut, "description": "Not on the watchlist"},
    503: {"model": ErrorOut, "description": "The database refused the write"},
}

router = APIRouter(tags=["classifications"], route_class=bounded_route(MAX_BODY_BYTES, _BAD_BODY))


async def classifications(session: AsyncSession, symbols: list[str]) -> list[Classification]:
    """Where each of `symbols` belongs, in their order; three queries at most."""
    rows = await AgentResultRepository(session).latest_for_symbols(symbols)
    saved = await SymbolClassificationRepository(session).all(symbols)
    return [
        classify(
            symbol,
            rows.get(symbol, {}),
            Correction(row.sector, row.niche) if (row := saved.get(symbol)) else None,
        )
        for symbol in symbols
    ]


async def _require_watched(session: AsyncSession, symbol: str) -> None:
    if symbol not in await WatchlistRepository(session).symbols():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{symbol} is not on the watchlist")


async def _commit(session: AsyncSession, write: Awaitable[None]) -> None:
    try:
        await write
        await session.commit()
    except SQLAlchemyError as exc:
        # The error's text carries the statement's values: only its kind is logged
        logger.error("Classification write failed", extra={"error": type(exc).__name__})
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The classification couldn't be saved"
        ) from None


@router.get("/classifications", response_model=ClassificationsOut)
async def list_classifications(
    session: AsyncSession = Depends(get_session),
) -> ClassificationsOut:
    symbols = await WatchlistRepository(session).symbols()
    return ClassificationsOut(
        sectors=[SectorOut(key=key, label=label) for key, label in SECTOR_LABELS.items()],
        stocks=[
            ClassificationOut.model_validate(found)
            for found in await classifications(session, symbols)
        ],
    )


@router.put(
    _ONE,
    response_model=ClassificationOut,
    responses={
        **_WRITE_ERRORS,
        413: {"model": ErrorOut, "description": "The body is over 4 KB"},
        422: {"model": ErrorOut, "description": "The correction can't be saved"},
    },
)
async def save_classification(
    body: ClassificationUpdate,
    symbol: str = Depends(symbol_param),
    session: AsyncSession = Depends(get_session),
) -> ClassificationOut:
    await _require_watched(session, symbol)
    if body.niche is not None and (problem := niche_error(body.niche)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    niche = (body.niche or "").strip() or None
    if body.sector is None and niche is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give a sector, a niche or both")
    (current,) = await classifications(session, [symbol])
    if current.sector == "fund" and body.sector is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A fund takes a niche only")
    await _commit(session, SymbolClassificationRepository(session).save(symbol, body.sector, niche))
    (saved,) = await classifications(session, [symbol])
    return ClassificationOut.model_validate(saved)


@router.delete(_ONE, status_code=status.HTTP_204_NO_CONTENT, responses=_WRITE_ERRORS)
async def remove_classification(
    symbol: str = Depends(symbol_param), session: AsyncSession = Depends(get_session)
) -> Response:
    await _require_watched(session, symbol)
    await _commit(session, SymbolClassificationRepository(session).delete(symbol))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
