"""DailyCloseRepository — finished sessions' closes, written once, read after."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.daily_close import DailyClose


class DailyCloseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, symbol: str, closes: Iterable[tuple[date, float]]) -> int:
        """Store the closes not stored yet; returns how many were new."""
        rows = dict(closes)
        if not rows:
            return 0
        # One statement, so a concurrent save of the same day is skipped, not a collision
        dialect = self._session.get_bind().dialect.name
        insert = sqlite.insert if dialect == "sqlite" else postgresql.insert
        stmt = (
            insert(DailyClose)
            .values([{"symbol": symbol, "day": d, "close": _money(v)} for d, v in rows.items()])
            .on_conflict_do_nothing(index_elements=["symbol", "day"])
            .returning(DailyClose.day)
        )
        return len((await self._session.execute(stmt)).all())

    async def between(
        self, symbols: Iterable[str], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]:
        """Each symbol's stored closes in [start, end]; a symbol with none is left out."""
        wanted = list(set(symbols))
        if not wanted:
            return {}
        stmt = select(DailyClose).where(
            DailyClose.symbol.in_(wanted), DailyClose.day >= start, DailyClose.day <= end
        )
        out: dict[str, dict[date, Decimal]] = {}
        for row in (await self._session.execute(stmt)).scalars():
            out.setdefault(row.symbol, {})[row.day] = row.close
        return out

    async def latest(self, symbols: Iterable[str]) -> dict[str, tuple[date, Decimal]]:
        """Each symbol's most recent stored close (symbols with none are left out)."""
        wanted = list(set(symbols))
        if not wanted:
            return {}
        last = (
            select(DailyClose.symbol, func.max(DailyClose.day).label("day"))
            .where(DailyClose.symbol.in_(wanted))
            .group_by(DailyClose.symbol)
            .subquery()
        )
        stmt = select(DailyClose).join(
            last, (DailyClose.symbol == last.c.symbol) & (DailyClose.day == last.c.day)
        )
        rows = (await self._session.execute(stmt)).scalars()
        return {row.symbol: (row.day, row.close) for row in rows}


def _money(value: float) -> Decimal:
    return Decimal(str(round(value, 6)))
