"""
GET /home — a row for every watched stock (ADR-0002 section 1).

Stored rows only: no provider and no model call, and a constant number of queries.
It says nothing about the portfolio.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.clock import market_today
from app.domain.explanations.home import home_stock
from app.domain.explanations.page import DISCLAIMER
from app.repositories.agent_results import AgentResultRepository
from app.repositories.watchlist import WatchlistRepository
from app.schemas.api import HomeOut, HomeStockOut

router = APIRouter(tags=["home"])


@router.get("/home", response_model=HomeOut)
async def get_home(session: AsyncSession = Depends(get_session)) -> HomeOut:
    symbols = await WatchlistRepository(session).symbols()
    rows = await AgentResultRepository(session).latest_for_symbols(symbols)
    today = market_today()
    return HomeOut(
        as_of=today,
        disclaimer=DISCLAIMER,
        stocks=[
            HomeStockOut.model_validate(home_stock(symbol, rows.get(symbol, {}), today))
            for symbol in symbols
        ],
    )
