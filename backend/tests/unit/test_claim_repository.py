"""A claim is added once and resolved once (the Postgres trigger: test_postgres_claims.py)."""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import select

from app.domain.claims import ClaimDraft
from app.models.claim import Claim
from app.repositories.claims import ClaimRepository

D1, D2, D3 = date(2026, 10, 22), date(2026, 10, 23), date(2026, 10, 26)

DRAFT = ClaimDraft(
    claim_type="eps_vs_consensus",
    metric="eps",
    direction="gte",
    threshold=1.7,
    due_event="quarterly_report",
    due_by=date(2026, 10, 30),
    baseline_value=1.6,
    baseline_period=date(2026, 7, 30),
    baseline_source="fmp",
)


async def _add(repo: ClaimRepository, draft: ClaimDraft, day: date, symbol: str = "AAPL") -> bool:
    return await repo.add(
        draft, symbol=symbol, agent="earnings", run_date=day, run_id="r1", signal="bullish"
    )


async def _claims(session) -> list[Claim]:
    stmt = select(Claim).order_by(Claim.symbol, Claim.run_date)
    return list((await session.execute(stmt)).scalars().all())


@pytest.mark.unit
async def test_a_claim_is_stored_open_with_its_test(db_session) -> None:
    assert await _add(ClaimRepository(db_session), DRAFT, D1) is True
    (claim,) = await _claims(db_session)
    assert (claim.metric, claim.direction, claim.threshold) == ("eps", "gte", 1.7)
    assert (claim.signal, claim.rule_version, claim.status) == ("bullish", 1, "open")
    assert claim.recorded_at is not None and claim.resolved_at is None


@pytest.mark.unit
async def test_the_first_claim_of_a_day_stands(db_session) -> None:
    repo = ClaimRepository(db_session)
    await _add(repo, DRAFT, D1)
    assert await _add(repo, replace(DRAFT, threshold=1.9, direction="lt"), D1) is False
    (claim,) = await _claims(db_session)
    assert (claim.threshold, claim.direction) == (1.7, "gte")


@pytest.mark.unit
async def test_only_a_claim_that_differs_from_the_latest_open_one_is_added(db_session) -> None:
    repo = ClaimRepository(db_session)
    await _add(repo, DRAFT, D1)
    assert await _add(repo, DRAFT, D2) is False
    assert await _add(repo, replace(DRAFT, threshold=1.8), D2) is True
    assert await _add(repo, DRAFT, D3) is True  # back to 1.7: a revision of 1.8
    assert await _add(repo, DRAFT, D1, symbol="JPM") is True  # another company
    assert [c.threshold for c in await _claims(db_session)] == [1.7, 1.8, 1.7, 1.7]


@pytest.mark.unit
async def test_a_resolved_claim_no_longer_stops_the_same_test(db_session) -> None:
    repo = ClaimRepository(db_session)
    await _add(repo, DRAFT, D1)
    (claim,) = await _claims(db_session)
    await repo.resolve(claim.id, status="held", actual_value=1.8)
    assert await _add(repo, DRAFT, D2) is True


@pytest.mark.unit
async def test_a_claim_is_resolved_once(db_session) -> None:
    repo = ClaimRepository(db_session)
    await _add(repo, DRAFT, D1)
    (claim,) = await _claims(db_session)
    assert await repo.resolve(
        claim.id,
        status="broken",
        reason="below consensus",
        actual_value=1.5,
        actual_period=date(2026, 10, 30),
        actual_source="fmp",
    )
    assert await repo.resolve(claim.id, status="held", actual_value=9.9) is False
    assert await repo.resolve("no-such-claim", status="held") is False
    await db_session.refresh(claim)
    assert (claim.status, claim.actual_value, claim.threshold) == ("broken", 1.5, 1.7)
    assert claim.resolved_at is not None


@pytest.mark.unit
async def test_open_is_not_a_resolution(db_session) -> None:
    with pytest.raises(ValueError, match="final"):
        await ClaimRepository(db_session).resolve("x", status="open")  # type: ignore[arg-type]


@pytest.mark.unit
def test_there_is_no_way_to_edit_or_delete_a_claim() -> None:
    assert {name for name in dir(ClaimRepository) if not name.startswith("_")} == {"add", "resolve"}
