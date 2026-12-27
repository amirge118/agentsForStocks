"""Insider-trade scoring and the insider (30%) + news (70%) sentiment blend."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.domain.signals import SignalLabel, direction

INSIDER_WEIGHT = 0.30
NEWS_WEIGHT = 0.70
INSIDER_LOOKBACK_DAYS = 90


@dataclass(frozen=True)
class SentimentScore:
    signal: SignalLabel
    confidence: float  # 0-100
    detail: str


@dataclass(frozen=True)
class InsiderDecision:
    """One person buying or selling on one day: what the score counts once."""

    is_buy: bool
    when: object  # as the provider gave it
    rows: tuple[dict, ...]  # the trade rows behind it (price tranches of one order)


def insider_decisions(trades: list[dict], now: datetime | None = None) -> list[InsiderDecision]:
    """The buys and sells of the last 90 days, one per person, day and direction."""
    cutoff = (now or datetime.now()) - timedelta(days=INSIDER_LOOKBACK_DAYS)
    found: dict[object, tuple[bool, object, list[dict]]] = {}
    for trade in trades:
        # yfinance columns vary between versions; 1.7 leaves Transaction empty and fills Text
        tx_type = " ".join(
            str(trade.get(column, "")) for column in ("Transaction", "transaction_type", "Text")
        ).lower()
        when = trade.get("Start Date", trade.get("filing_date"))
        try:
            if when and datetime.fromisoformat(str(when)[:19]) < cutoff:
                continue
        except ValueError:
            pass
        is_buy = "buy" in tx_type or "purchase" in tx_type
        if not is_buy and "sell" not in tx_type and "sale" not in tx_type:
            continue
        insider = str(trade.get("Insider") or "").strip().lower()
        # Without a name, separate rows can't be told to be one decision
        key = (insider, str(when)[:10], is_buy) if insider else len(found)
        found.setdefault(key, (is_buy, when, []))[2].append(trade)
    return [InsiderDecision(is_buy, when, tuple(rows)) for is_buy, when, rows in found.values()]


def score_insider_trades(trades: list[dict], now: datetime | None = None) -> SentimentScore:
    """
    Buy rate over the last 90 days: > 60% bullish, < 30% bearish. One decision per
    person, day and direction: a Form 4 reports each price tranche as its own row,
    which would let one large sale outvote several separate purchases.
    """
    if not trades:
        return SentimentScore("neutral", 50.0, "No insider trade data")

    decisions = insider_decisions(trades, now)
    buys = sum(d.is_buy for d in decisions)
    sells = len(decisions) - buys

    total = buys + sells
    if total == 0:
        return SentimentScore(
            "neutral", 50.0, f"No recent insider trades ({INSIDER_LOOKBACK_DAYS}d)"
        )
    buy_rate = buys / total
    detail = f"buys={buys} sells={sells} ({buy_rate:.0%} buy rate, {INSIDER_LOOKBACK_DAYS}d)"
    if buy_rate > 0.60:
        return SentimentScore("bullish", min(buy_rate * 100, 90.0), detail)
    if buy_rate < 0.30:
        return SentimentScore("bearish", min((1 - buy_rate) * 100, 90.0), detail)
    return SentimentScore("neutral", 50.0, detail)


@dataclass(frozen=True)
class Headline:
    """A news item; everything but the title is as the provider gave it, or None."""

    title: str
    publisher: object = None
    published: object = None
    link: object = None


def headline_items(news: list[dict], limit: int = 10) -> list[Headline]:
    """The items with a title, from yfinance news (old and new payload shapes)."""
    items = []
    for article in news[:limit]:
        content = _mapping(article.get("content"))
        title = article.get("title") or article.get("headline") or content.get("title")
        if not title:
            continue
        items.append(
            Headline(
                title=str(title),
                publisher=article.get("publisher")
                or _mapping(content.get("provider")).get("displayName"),
                published=content.get("pubDate") or _epoch_day(article.get("providerPublishTime")),
                link=article.get("link")
                or _mapping(content.get("canonicalUrl")).get("url")
                or _mapping(content.get("clickThroughUrl")).get("url"),
            )
        )
    return items


def headlines(news: list[dict], limit: int = 10) -> list[str]:
    """Non-empty titles from yfinance news items."""
    return [item.title for item in headline_items(news, limit)]


def _mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _epoch_day(value: object) -> str | None:
    """Epoch seconds (yfinance's old news shape) as an ISO day."""
    if not isinstance(value, int | float):
        return None
    try:
        return datetime.fromtimestamp(value, UTC).date().isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def blend(insider: SentimentScore, news: SentimentScore) -> SentimentScore:
    combined = (
        direction(insider.signal) * INSIDER_WEIGHT * insider.confidence / 100
        + direction(news.signal) * NEWS_WEIGHT * news.confidence / 100
    )
    if combined > 0.1:
        label: SignalLabel = "bullish"
    elif combined < -0.1:
        label = "bearish"
    else:
        label = "neutral"
    return SentimentScore(
        label, min(abs(combined) * 100 + 40.0, 95.0), f"composite={combined:+.2f}"
    )
