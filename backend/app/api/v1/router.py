"""
All /api/v1 routes. Every route requires an API key (app/api/auth.py) and is
covered by RequestLoggingMiddleware (added in main.py). /health stays public.
"""

from fastapi import APIRouter, Depends

from app.api.auth import require_api_key
from app.api.v1.endpoints import (
    agents,
    classifications,
    home,
    layouts,
    llm,
    outcomes,
    portfolio,
    runs,
    symbols,
    watchlist,
)

api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_api_key)])
api_router.include_router(agents.router)
api_router.include_router(symbols.router)
api_router.include_router(runs.router)
api_router.include_router(llm.router)
api_router.include_router(watchlist.router)
api_router.include_router(outcomes.router)
api_router.include_router(portfolio.router)
api_router.include_router(layouts.router)
api_router.include_router(home.router)
api_router.include_router(classifications.router)
