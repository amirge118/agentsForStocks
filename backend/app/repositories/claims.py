"""
ClaimRepository — a claim is added once and resolved once. There is deliberately no method
that edits or deletes one (on Postgres a trigger refuses it too: migration 0012).
"""

from datetime import date
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.domain.claims import FINAL_STATUSES, ClaimDraft, FinalStatus, Source, same_test
from app.models.claim import Claim


class ClaimRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        draft: ClaimDraft,
        *,
        symbol: str,
        agent: str,
        run_date: date,
        run_id: str,
        signal: str,
    ) -> bool:
        """
        Store `draft` as an open claim. False when nothing was written: the latest open
        claim of this kind states the same test about the same report, or this day already
        has one (the first claim of a day stands).
        """
        latest = (
            await self._session.execute(
                select(Claim.rule_version, Claim.direction, Claim.threshold, Claim.baseline_period)
                .where(
                    Claim.symbol == symbol,
                    Claim.agent == agent,
                    Claim.claim_type == draft.claim_type,
                    Claim.status == "open",
                )
                .order_by(Claim.run_date.desc())
                .limit(1)
            )
        ).first()
        if latest is not None and same_test(
            draft,
            rule_version=latest.rule_version,
            direction=latest.direction,
            threshold=latest.threshold,
            baseline_period=latest.baseline_period,
        ):
            return False
        dialect = self._session.get_bind().dialect.name
        insert = sqlite.insert if dialect == "sqlite" else postgresql.insert
        stmt = (
            insert(Claim)
            .values(
                id=str(uuid4()),
                symbol=symbol,
                agent=agent,
                run_date=run_date,
                run_id=run_id,
                signal=signal,
                claim_type=draft.claim_type,
                rule_version=draft.rule_version,
                metric=draft.metric,
                direction=draft.direction,
                threshold=draft.threshold,
                baseline_value=draft.baseline_value,
                baseline_period=draft.baseline_period,
                baseline_source=draft.baseline_source,
                due_event=draft.due_event,
                due_by=draft.due_by,
                recorded_at=utcnow(),
                status="open",
            )
            .on_conflict_do_nothing(index_elements=["symbol", "agent", "claim_type", "run_date"])
            .returning(Claim.id)
        )
        return (await self._session.execute(stmt)).first() is not None

    async def resolve(
        self,
        claim_id: str,
        *,
        status: FinalStatus,
        reason: str | None = None,
        actual_value: float | None = None,
        actual_period: date | None = None,
        actual_source: Source | None = None,
    ) -> bool:
        """Close an open claim; False when it is already resolved (or there is none)."""
        if status not in FINAL_STATUSES:
            raise ValueError(f"Not a final claim status: {status!r}")
        stmt = (
            update(Claim)
            .where(Claim.id == claim_id, Claim.status == "open")
            .values(
                status=status,
                status_reason=reason,
                actual_value=actual_value,
                actual_period=actual_period,
                actual_source=actual_source,
                resolved_at=utcnow(),
            )
            .returning(Claim.id)
        )
        return (await self._session.execute(stmt)).first() is not None
