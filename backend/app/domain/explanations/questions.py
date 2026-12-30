"""
The sentences under the page's questions, from the stored results of one symbol.

Stored results are read defensively: they were written by older code too. A missing
figure is "אין נתון" with a reason, never a 0.
"""

import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.domain.explanations import thresholds as limit
from app.domain.explanations.sentence import (
    Figure,
    Sentence,
    Tone,
    day,
    decimal,
    money,
    number,
    percent,
    provider_text,
    shown,
    signed,
    whole,
)
from app.domain.explanations.stock import next_report
from app.domain.explanations.stored_markers import (
    factor_has_data,
    insider_data_missing,
    known_multiples,
    news_missing_reason,
    no_recent_insider_trades,
)
from app.domain.sentiment import INSIDER_LOOKBACK_DAYS
from app.domain.valuation import MAX_GROWTH

# Above this the valuation model doesn't fit (T-31; the valuation agent's own limit,
# IMPLAUSIBLE_MARGIN_OF_SAFETY — a test keeps the two equal)
UNFIT_MARGIN_ABOVE = 1.0
# Only where nothing else explains the gap
_NOT_RETURNED = "ספק הנתונים לא החזיר אותו"
_YEAR = re.compile(r"[0-9]{4}")
_MULTIPLE_WORDS = {"P/E": "לרווח", "P/B": "להון", "P/S": "למכירות"}


@dataclass(frozen=True)
class StoredResult:
    """One agent's latest stored result."""

    run_date: date
    result: Mapping[str, Any]

    def __post_init__(self) -> None:
        # A row that isn't an object at all reads as an empty result
        if not isinstance(self.result, Mapping):
            object.__setattr__(self, "result", {})

    @property
    def data_date(self) -> date:
        """The day it was really produced: a reused result is a copy of an older one."""
        try:
            return date.fromisoformat(str(self.result.get("reused_from")))
        except ValueError:
            return self.run_date


Results = Mapping[str, StoredResult]

AGENT_WORDS = {
    "broad_analysis": "סקירת החברה",
    "financial_history": "ההיסטוריה הפיננסית",
    "moat": "היתרון התחרותי",
    "fundamentals": "המדדים הפיננסיים",
    "growth": "הצמיחה",
    "earnings": "הדוחות מול התחזיות",
    "valuation": "הערכת השווי",
    "risk": "הסיכונים",
    "technicals": "הניתוח הטכני",
    "sentiment": "החדשות והמנהלים",
    "market_scanner": "סורק השוק",
    "institutional": "הגופים המוסדיים",
}

# The names AgentRunner records in data_gaps → what a reader calls them
_INPUT_WORDS = {
    "info": "נתוני השוק",
    "profile": "פרופיל החברה",
    "ratios": "היחסים הפיננסיים",
    "balance": "המאזן",
    "income": "דוחות הרווח",
    "cash_flow": "דוחות תזרים המזומנים",
    "fmp_cash_flow": "דוחות תזרים המזומנים",
    "fmp_profile": "פרופיל החברה",
    "fmp_income": "דוחות הרווח",
    "surprises": "הדוחות הרבעוניים",
    "earnings_dates": "לוח הדוחות",
    "history": "מחירי המניה",
    "insider_trades": "עסקאות המנהלים",
    "headlines": "כותרות החדשות",
    "holders": "רשימת הגופים המוסדיים",
}


class _Agent:
    """Builds one agent's sentences: its id prefix, date and data gaps."""

    def __init__(self, question: str, name: str, stored: StoredResult) -> None:
        self.question = question
        self.name = name
        self.stored = stored
        self.result = stored.result
        self.data_date = stored.data_date

    def say(self, finding: str, tone: Tone, text: str, *figures: Figure) -> Sentence:
        return Sentence(
            f"{self.question}.{finding}", self.name, self.data_date, tone, text, figures
        )

    def missing(self, finding: str, what: str, *inputs: str, why: str = "") -> Sentence:
        """ "אין נתון", with the empty inputs behind it when the run recorded any."""
        gaps = self.result.get("data_gaps")
        gaps = gaps if isinstance(gaps, list) else []
        empty = [_INPUT_WORDS[i] for i in inputs if i in gaps and i in _INPUT_WORDS]
        if empty:
            why = f"חסרים: {', '.join(dict.fromkeys(empty))}"
        reason = f", כי {why}" if why else ""
        return self.say(finding, "no_data", f"אין נתון על {what}{reason}.")


def _agent(
    results: Results, question: str, name: str, body: Callable[[_Agent], list[Sentence]]
) -> list[Sentence]:
    """The agent's sentences, or one saying its analysis isn't there."""
    stored = results.get(name)
    if stored is None:
        text = f"אין נתון: הניתוח של {AGENT_WORDS[name]} עוד לא רץ."
        return [Sentence(f"{question}.{name}_not_run", name, None, "no_data", text, ())]
    return body(_Agent(question, name, stored))


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _rows(value: object) -> list[Mapping[str, Any]]:
    return [_mapping(row) for row in value] if isinstance(value, list) else []


# 1. What does the company do?
def company_name(result: Mapping[str, Any], symbol: str) -> Figure | None:
    """The provider's name, sanitised; None when there is none beyond the symbol."""
    name = provider_text("name", result.get("company_name"))
    if name and name.display.upper() == symbol.upper():  # what's stored when there is no name
        return None
    return name


def _profile(a: _Agent, symbol: str) -> list[Sentence]:
    name = company_name(a.result, symbol)
    industry = provider_text("industry", a.result.get("industry"))
    sector = provider_text("sector", a.result.get("sector"))
    cap = number(a.result.get("market_cap_b"))
    market_cap = money("market_cap", cap) if cap is not None and cap > 0 else None
    if not (industry or sector or market_cap):
        return [a.missing("profile", "תחום הפעילות ושווי השוק", "profile", "info")]

    subject = "החברה {name}" if name else "החברה"
    where = ", ".join(
        part
        for part, figure in (("בענף {industry}", industry), ("בסקטור {sector}", sector))
        if figure
    )
    parts = [f"{subject} פועלת {where}."] if where else []
    if market_cap:
        cap_subject = "שלה" if where else f"של {subject}"
        parts.append(f"שווי השוק {cap_subject} הוא {{market_cap}} {market_cap.unit}.")
    for what, figure in (("הענף", industry), ("הסקטור", sector), ("שווי השוק", market_cap)):
        if not figure:
            parts.append(f"אין נתון על {what}.")
    text = " ".join(parts)
    figures = [f for f in (name, industry, sector, market_cap) if f]
    return [a.say("profile", "neutral", text, *figures)]


# 2. Is the business good?
def _gross_margin(a: _Agent) -> list[Sentence]:
    # 0 is what an empty list of margins averages to (banks, insurers): unknown
    margin = number(a.result.get("avg_gross_margin"))
    if not margin:
        why = "לא התקבל ערך כזה, או שהמדד לא קיים בעסק מהסוג הזה"
        return [a.missing("gross_margin", "הרווח הגולמי", "ratios", why=why)]
    figure = percent("margin", margin, sign=False)
    if shown(figure) >= limit.GROSS_MARGIN_HIGH_FROM:
        tone, band = "good", "גבוהה"
    elif shown(figure) >= limit.GROSS_MARGIN_MEDIUM_FROM:
        tone, band = "neutral", "בינונית"
    else:
        tone, band = "bad", "נמוכה"
    text = f"הרווח הגולמי הממוצע הוא {{margin}} מההכנסות, רמה {band}."
    sentences = [a.say("gross_margin", tone, text, figure)]
    # A variance of 0 is what fewer than two years give: unknown, not perfectly steady
    variance = number(a.result.get("gross_margin_variance"))
    if variance is None or variance <= 0:
        why = "צריך לפחות שתי שנים של נתונים"
        sentences.append(a.missing("margin_swing", "יציבות הרווח הגולמי", "ratios", why=why))
        return sentences
    root = math.sqrt(variance)
    points = decimal("swing", root * 100, 1).display
    figure = Figure("swing", root, points, "נקודות אחוז")
    swing = shown(figure) / 100
    if swing <= limit.MARGIN_SWING_STEADY_UP_TO:
        tone, words = "good", "יציב משנה לשנה"
    elif swing <= limit.MARGIN_SWING_MODERATE_UP_TO:
        tone, words = "neutral", "משתנה במידה מתונה משנה לשנה"
    else:
        tone, words = "bad", "לא יציב משנה לשנה"
    text = f"הרווח הגולמי {words}. התנודה האופיינית היא {{swing}} {figure.unit}."
    sentences.append(a.say("margin_swing", tone, text, figure))
    return sentences


def _cash_flow(a: _Agent) -> list[Sentence]:
    cagr = number(a.result.get("fcf_cagr"))
    if cagr is None:
        why = "צריך לפחות שתי שנים, ותזרים חיובי בתחילת התקופה ובסופה"
        return [a.missing("cash_flow", "קצב השינוי בתזרים המזומנים", "cash_flow", why=why)]
    figure = percent("cagr", cagr)
    if shown(figure) == 0:
        tone, words = "neutral", "כמעט לא השתנה"
    elif shown(figure) >= limit.CASH_FLOW_GROWING_FROM:
        tone, words = "good", "גדל"
    else:
        tone, words = "bad", "קטן"
    text = (
        f"תזרים המזומנים החופשי, הכסף שנשאר אחרי ההשקעות, {words}. "
        "השינוי הממוצע בשנה הוא {cagr}."
    )
    return [a.say("cash_flow", tone, text, figure)]


def _factors(a: _Agent) -> list[Sentence]:
    factors = _rows(a.result.get("factors"))
    known = [f for f in factors if factor_has_data(f)]
    if not known:
        return [a.missing("factors", "המדדים הפיננסיים", "data", why="לא התקבלו נתוני השוק")]
    positive = sum(f.get("signal") == "bullish" for f in known)
    text = (
        "בדקנו רווחיות, צמיחה, חוסן פיננסי ומחיר. "
        "מספר המדדים החיוביים הוא {positive} מתוך {total}."
    )
    figures = [whole("positive", positive), whole("total", len(known))]
    if unknown := len(factors) - len(known):
        text += " מספר המדדים בלי נתון הוא {unknown}."
        figures.append(whole("unknown", unknown))
    tone: Tone = "neutral"
    if positive >= limit.FACTORS_GOOD_FROM:
        tone = "good"
    elif (
        positive <= limit.FACTORS_BAD_UP_TO
        and len(known) == len(factors)
        and any(f.get("signal") == "bearish" for f in known)
    ):
        tone = "bad"
    return [a.say("factors", tone, text, *figures)]


# 3. Is it growing?
def _growth_band(figure: Figure) -> tuple[Tone, str]:
    rate = shown(figure)
    if rate == 0:
        return "neutral", "כמעט לא השתנו"
    if rate >= limit.GROWTH_FAST_FROM:
        return "good", "צמחו בקצב מהיר"
    if rate >= limit.GROWTH_MODERATE_FROM:
        return "good", "צמחו בקצב בינוני"
    if rate >= limit.GROWTH_SLOW_FROM:
        return "neutral", "צמחו לאט"
    return "bad", "ירדו"


def _latest_growth(a: _Agent) -> list[Sentence]:
    rows = _rows(_mapping(a.result.get("evidence")).get("revenue_growth"))
    rate = number(rows[0].get("growth")) if rows else None
    year = str(rows[0].get("year") or "") if rows else ""
    if rate is None or not _YEAR.fullmatch(year):
        why = "בתוצאה השמורה אין השוואה תקינה בין שתי שנים"
        return [a.missing("latest_revenue", "השינוי בהכנסות בשנה האחרונה", "income", why=why)]
    growth = percent("growth", rate)
    tone, words = _growth_band(growth)
    return [
        a.say(
            "latest_revenue",
            tone,
            f"בשנת {{year}} ההכנסות {words}. השינוי לעומת השנה הקודמת הוא {{growth}}.",
            Figure("year", year, year),
            growth,
        )
    ]


def _average_growth(a: _Agent) -> list[Sentence]:
    cagr = number(a.result.get("revenue_cagr"))
    if cagr is None:
        why = "צריך לפחות שתי שנים של הכנסות"
        return [a.missing("revenue_trend", "קצב הצמיחה הרב-שנתי", "income", why=why)]
    figure = percent("cagr", cagr)
    tone, words = _growth_band(figure)
    return [
        a.say(
            "revenue_trend",
            tone,
            f"לאורך כמה שנים ההכנסות {words}. השינוי הממוצע בשנה הוא {{cagr}}.",
            figure,
        )
    ]


def _beats(a: _Agent) -> list[Sentence]:
    quarters = number(a.result.get("quarters_analyzed"))
    rate = number(a.result.get("beat_rate"))
    # With no quarters the stored beat rate is 0: unknown, not "never beats"
    if not quarters or rate is None or not 0 <= rate <= 1:
        return [a.missing("beats", "הדוחות מול תחזיות האנליסטים", "surprises")]
    count = int(quarters)
    if count < limit.BEAT_MIN_QUARTERS:
        return [
            a.say(
                "beats",
                "no_data",
                "יש פחות מדי דוחות כדי לדעת אם החברה עוקפת את תחזיות האנליסטים. "
                "מספר הדוחות שנבדקו הוא {quarters}.",
                whole("quarters", count),
            )
        ]
    beats = round(rate * count)
    if beats / count >= limit.BEATS_USUALLY_FROM:
        tone, words = "good", "לרוב עוקפת את תחזיות האנליסטים"
    elif beats / count <= limit.BEATS_RARELY_UP_TO:
        tone, words = "bad", "רק לעתים רחוקות עוקפת את תחזיות האנליסטים"
    else:
        tone, words = "neutral", "לפעמים עוקפת את תחזיות האנליסטים ולפעמים לא"
    text = f"החברה {words}. זה קרה ב-{{beats}} מתוך {{reports}} הדוחות האחרונים."
    return [a.say("beats", tone, text, whole("beats", beats), whole("reports", count))]


# 4. Is it expensive?
def _price(a: _Agent) -> list[Sentence]:
    value = number(a.result.get("avg_intrinsic_value"))
    margin = number(a.result.get("margin_of_safety"))
    cap = number(a.result.get("market_cap"))
    inputs = ("info", "fmp_income", "fmp_cash_flow", "fmp_profile")
    evidence = a.result.get("evidence")  # absent: stored before the currencies were read
    if isinstance(evidence, Mapping) and evidence.get("currencies_differ") is True:
        return [
            a.say(
                "model_unfit",
                "no_data",
                "אין נתון: הדוחות הכספיים של החברה הם במטבע אחר משווי השוק שלה, "
                "ולכן אין הערכת שווי ואין סימן.",
            )
        ]
    if value is None or value <= 0:
        why = "לא ניתן היה לחשב לחברה שווי מוערך"
        return [a.missing("margin", "מחיר המניה מול השווי", *inputs, why=why)]
    # Without a market cap there is nothing to compare: a stored 0 means unknown
    if margin is None or (cap is not None and cap <= 0):
        why = "שווי השוק של החברה לא ידוע"
        return [a.missing("margin", "מחיר המניה מול השווי", *inputs, why=why)]
    # On the stored figure, as the agent and the panel decide it: no figure is shown here
    if margin > UNFIT_MARGIN_ABOVE:
        return [
            a.say(
                "model_unfit",
                "no_data",
                "אין נתון: מודל הערכת השווי לא מתאים לחברה הזאת, ולכן הוא לא נותן סימן.",
            )
        ]
    figure = percent("margin", margin)
    if shown(figure) > limit.MARGIN_OF_SAFETY_NEAR_UP_TO:
        tone, words = "good", "נמוך מההערכה שלנו לשווי החברה"
    elif shown(figure) >= -limit.MARGIN_OF_SAFETY_NEAR_UP_TO:
        tone, words = "neutral", "קרוב להערכה שלנו לשווי החברה"
    else:
        tone, words = "bad", "גבוה מההערכה שלנו לשווי החברה"
    fits = a.result.get("cash_flow_dcf_fits") is not False  # absent: stored before the flag
    sentences = [
        a.say(
            "margin",
            tone if fits else "neutral",
            f"המחיר בשוק {words}. מרווח הביטחון הוא {{margin}}.",
            figure,
        )
    ]
    if not fits:
        sentences.append(
            a.say(
                "weak_fit",
                "neutral",
                "ההתאמה של המודל חלשה: הוא מבוסס על תזרים מזומנים, "
                "ולכן מתאים פחות לבנקים ולחברות ביטוח.",
            )
        )
    sentences.append(_implied_growth(a, fits))
    return sentences


def _implied_growth(a: _Agent, fits: bool) -> Sentence:
    implied = number(a.result.get("implied_growth"))
    own = number(a.result.get("growth_rate"))
    # A default stands in without a revenue history: not the company's own, nothing to compare
    if str(a.result.get("growth_source", "")).startswith("no revenue history"):
        return _assumed_growth(a, implied, own)
    if implied is None or own is None:
        why = "לא ניתן היה לחשב אותה"
        return a.missing("implied_growth", "הצמיחה שהמחיר מניח", "fmp_income", why=why)
    if not 0 < own < MAX_GROWTH:  # clamped: not the company's own rate
        return _limited_growth(a, implied)
    priced, grown = percent("implied", implied), percent("own", own)
    if shown(priced) > shown(grown):
        tone, words = "bad", "יותר מקצב"
    elif shown(priced) < shown(grown):
        tone, words = "good", "פחות מקצב"
    else:
        tone, words = "neutral", "דומה לקצב"
    return a.say(
        "implied_growth",
        tone if fits else "neutral",
        f"המחיר מניח צמיחה של {{implied}} בשנה. זה {words} הצמיחה של החברה עצמה, שהוא {{own}}.",
        priced,
        grown,
    )


def _assumed_growth(a: _Agent, implied: float | None, assumed: float | None) -> Sentence:
    text = "אין היסטוריית הכנסות"
    figures = []
    if assumed is not None:
        text += ", ולכן המודל הניח צמיחה של {assumed}"
        figures.append(percent("assumed", assumed, sign=False))
    text += "."
    if implied is not None:
        text += " המחיר עצמו מניח צמיחה של {implied} בשנה."
        figures.append(percent("implied", implied))
    return a.say("implied_growth", "neutral", text, *figures)


def _limited_growth(a: _Agent, implied: float) -> Sentence:
    text = (
        "המחיר מניח צמיחה של {implied} בשנה. המודל מגביל את ההנחה שלו לצמיחת החברה "
        "לטווח שבין {lowest} ל-{highest}, וההנחה כאן נמצאת בקצה הטווח. "
        "לכן אין כאן השוואה לצמיחה של החברה עצמה."
    )
    figures = (
        percent("implied", implied),
        percent("lowest", 0.0, sign=False),
        percent("highest", MAX_GROWTH, sign=False),
    )
    return a.say("implied_growth", "neutral", text, *figures)


def _multiples(a: _Agent) -> list[Sentence]:
    factor = next((f for f in _rows(a.result.get("factors")) if f.get("name") == "valuation"), {})
    known = known_multiples(str(factor.get("detail", "")))
    names = [_MULTIPLE_WORDS[name] for name in known]
    listed = f"{', '.join(names[:-1])} ו{names[-1]}" if len(names) > 1 else ""
    sentences: dict[str, tuple[Tone, str]] = {
        "bullish": ("good", f"לפי מכפילי המחיר, {listed}, המניה לא נראית יקרה."),
        "neutral": ("neutral", f"מכפילי המחיר, {listed}, נותנים תמונה מעורבת."),
        "bearish": ("bad", f"לפי מכפילי המחיר, {listed}, המניה נראית יקרה."),
    }
    found = sentences.get(str(factor.get("signal")))
    if found is None or not listed:
        why = "פחות משניים מהם ידועים"
        return [a.missing("multiples", "מכפילי המחיר", "data", why=why)]
    return [a.say("multiples", *found)]


def _not_returned(a: _Agent, field: str) -> str:
    """The reason for a stored null; a 0 or an absent field may have other causes."""
    return _NOT_RETURNED if field in a.result and a.result[field] is None else ""


# 5. What can go wrong?
def _debt(a: _Agent, lender: bool) -> list[Sentence]:
    ratio = number(a.result.get("debt_to_equity"))
    if ratio is None:
        why = _not_returned(a, "debt_to_equity")
        return [a.missing("debt", "היחס בין החוב להון", "ratios", "info", why=why)]
    figure = decimal("ratio", ratio)
    if shown(figure) < 0:  # negative equity: a low number here would read as little debt
        return [
            a.say(
                "debt",
                "bad",
                "ההון העצמי שלילי, ולכן היחס בין חוב להון לא מלמד על גודל החוב. "
                "היחס הוא {ratio}.",
                figure,
            )
        ]
    if lender:
        text = (
            "היחס בין חוב להון הוא {ratio}. בחברות פיננסיות ובחברות ביטוח חוב הוא חלק מהעסק, "
            "ולכן אי אפשר לשפוט אותו כמו בחברה אחרת."
        )
        return [a.say("debt", "neutral", text, figure)]
    if shown(figure) > limit.DEBT_HEAVY_ABOVE:
        tone, words = "bad", "כבד"
    elif shown(figure) >= limit.DEBT_MODERATE_FROM:
        tone, words = "neutral", "מתון"
    else:
        tone, words = "good", "נמוך"
    text = f"החוב {words} ביחס להון של בעלי המניות. היחס בין חוב להון הוא {{ratio}}."
    return [a.say("debt", tone, text, figure)]


def _current_ratio(a: _Agent) -> list[Sentence]:
    ratio = number(a.result.get("current_ratio"))
    if not ratio:  # exactly 0 is what stands for unknown
        why = _not_returned(a, "current_ratio")
        return [a.missing("current_ratio", "היחס השוטף", "ratios", "info", why=why)]
    figure = decimal("ratio", ratio)
    if shown(figure) >= limit.CURRENT_RATIO_HEALTHY_FROM:
        tone, words = "good", "מכסים היטב את החובות הקרובים"
    elif shown(figure) >= limit.CURRENT_RATIO_TIGHT_FROM:
        tone, words = "neutral", "מכסים את החובות הקרובים, בלי מרווח גדול"
    else:
        tone, words = "bad", "לא מספיקים לכיסוי כל החובות הקרובים"
    text = f"הנכסים לטווח קצר {words}. היחס השוטף הוא {{ratio}}."
    return [a.say("current_ratio", tone, text, figure)]


def _beta(a: _Agent) -> list[Sentence]:
    beta = number(a.result.get("beta"))
    if not beta:  # exactly 0 is what stands for unknown
        why = _not_returned(a, "beta")
        return [a.missing("beta", "התנודתיות של המניה מול השוק", "info", why=why)]
    figure = decimal("beta", beta)
    if shown(figure) > limit.BETA_MORE_THAN_MARKET_ABOVE:
        tone, words = "bad", "יותר מהשוק"
    elif shown(figure) >= limit.BETA_LIKE_MARKET_FROM:
        tone, words = "neutral", "בערך כמו השוק"
    else:
        tone, words = "good", "פחות מהשוק"
    text = f"המניה נוטה לזוז {words}. הביטא היא {{beta}}."
    return [a.say("beta", tone, text, figure)]


# 6. What is happening now?
def _trend(a: _Agent) -> list[Sentence]:
    composite = number(a.result.get("composite"))
    # Without enough price history the stored composite is 0 and there are no strategies
    if composite is None or not a.result.get("strategies"):
        why = "אין מספיק היסטוריית מחירים"
        return [a.missing("trend", "מגמת המחיר", "data", why=why)]
    figure = signed("composite", composite, 2)
    if shown(figure) >= limit.COMPOSITE_UP_FROM:
        tone, words = "good", "נוטה כלפי מעלה"
    elif shown(figure) <= limit.COMPOSITE_DOWN_UP_TO:
        tone, words = "bad", "נוטה כלפי מטה"
    else:
        tone, words = "neutral", "לא נוטה בבירור לאף כיוון"
    text = (
        f"המדד הטכני, שמשקלל כמה מדדי מחיר, {words}. "
        "הוא נע בין {scale_low} ל-{scale_high}, וכאן הוא {composite}."
    )
    scale = (Figure("scale_low", -1, "-1"), Figure("scale_high", 1, "+1"))
    return [a.say("trend", tone, text, *scale, figure)]


_SIGNAL_TONES: dict[str, Tone] = {"bullish": "good", "bearish": "bad", "neutral": "neutral"}


def _insiders(a: _Agent) -> list[Sentence]:
    insider = _mapping(a.result.get("insider"))
    detail = str(insider.get("detail", ""))
    signal = str(insider.get("signal"))
    if signal not in _SIGNAL_TONES or insider_data_missing(detail):
        why = _NOT_RETURNED if insider_data_missing(detail) else ""
        return [a.missing("insiders", "עסקאות של מנהלים", "insider_trades", why=why)]
    days = Figure("days", INSIDER_LOOKBACK_DAYS, str(INSIDER_LOOKBACK_DAYS), "ימים")
    if no_recent_insider_trades(detail):
        text = "לא דווחו קניות או מכירות של מנהלים ב-{days} הימים האחרונים."
    elif signal == "bullish":
        text = "רוב העסקאות של המנהלים ב-{days} הימים האחרונים היו קניות."
    elif signal == "bearish":
        text = "רוב העסקאות של המנהלים ב-{days} הימים האחרונים היו מכירות."
    else:
        text = "בעסקאות של המנהלים ב-{days} הימים האחרונים אין נטייה ברורה."
    return [a.say("insiders", _SIGNAL_TONES[signal], text, days)]


def _news(a: _Agent) -> list[Sentence]:
    news = _mapping(a.result.get("news"))
    signal = str(news.get("signal"))
    unread = news_missing_reason(str(news.get("detail", "")))
    if signal not in _SIGNAL_TONES or unread:
        return [a.missing("news", "החדשות האחרונות", "headlines", why=unread or "")]
    words = {"bullish": "חיובי", "bearish": "שלילי", "neutral": "ניטרלי"}[signal]
    return [a.say("news", _SIGNAL_TONES[signal], f"הטון של הכותרות האחרונות {words}.")]


def _sma(a: _Agent) -> list[Sentence]:
    gap = number(_mapping(a.result.get("metrics")).get("price_vs_sma20_pct"))
    if gap is None:
        what = "המחיר מול הממוצע של 20 ימי המסחר"
        return [a.missing("price_vs_average", what, "history", "info")]
    figure = percent("gap", gap / 100)  # stored in percent units
    if shown(figure) > 0:
        words = "מעל הממוצע"
    elif shown(figure) < 0:
        words = "מתחת לממוצע"
    else:
        words = "כמעט שווה לממוצע"
    text = f"המחיר {words} של 20 ימי המסחר האחרונים. הפער הוא {{gap}}."
    return [a.say("price_vs_average", "neutral", text, figure)]


def _institutions(a: _Agent) -> list[Sentence]:
    sentences: dict[str, tuple[Tone, str]] = {
        "accumulating": ("good", "גופים מוסדיים גדולים הגדילו לאחרונה את האחזקות שלהם."),
        "distributing": ("bad", "גופים מוסדיים גדולים הקטינו לאחרונה את האחזקות שלהם."),
        "flat": ("neutral", "האחזקות של הגופים המוסדיים הגדולים כמעט לא השתנו לאחרונה."),
    }
    found = sentences.get(str(a.result.get("direction")))
    if found is None:
        why = _NOT_RETURNED if a.result.get("direction") == "unknown" else ""
        return [a.missing("institutions", "תנועת הגופים המוסדיים", "holders", why=why)]
    return [a.say("institutions", *found)]


def _next_report(a: _Agent, today: date) -> list[Sentence]:
    found = next_report(a.stored, today)
    a.data_date = found.read_on  # the sentence is as old as the date it reports
    if found.date is not None:
        text = "הדוח הבא צפוי בתאריך {date}."
        return [a.say("next_report", "neutral", text, day("date", found.date))]
    if found.missing == "passed":
        why = "התאריך שנשמר כבר עבר"
        return [a.missing("next_report", "מועד הדוח הבא", why=why)]
    why = _NOT_RETURNED if a.result.get("next_earnings") == "Unknown" else ""
    return [a.missing("next_report", "מועד הדוח הבא", "earnings_dates", why=why)]


# id → (agent, its sentences), in page order
_SECTIONS: dict[str, tuple[tuple[str, Callable[[_Agent], list[Sentence]]], ...]] = {
    "company": (),  # the profile needs the symbol: added per page
    "business": (
        ("moat", _gross_margin),
        ("financial_history", _cash_flow),
        ("fundamentals", _factors),
    ),
    "growth": (
        ("growth", _latest_growth),
        ("financial_history", _average_growth),
        ("earnings", _beats),
    ),
    "price": (("valuation", _price), ("fundamentals", _multiples)),
    "risk": (("risk", _current_ratio), ("risk", _beta)),  # the debt is added per page
    "now": (("technicals", _trend), ("sentiment", _insiders), ("sentiment", _news)),
    # "what would change our mind" is built in change_mind.py: added by page.py
    "change_mind": (),
}

QUESTION_IDS: tuple[str, ...] = tuple(_SECTIONS)


def company_questions(
    symbol: str, results: Results, today: date
) -> list[tuple[str, list[Sentence]]]:
    """All seven questions of a company's page. `today`: a report date before it has passed."""
    now = (
        ("market_scanner", _sma),
        ("institutional", _institutions),
        ("earnings", lambda a: _next_report(a, today)),
    )
    # The same stored flag as the price caveat: a lender or an insurer
    valuation = results.get("valuation")
    lender = valuation is not None and valuation.result.get("cash_flow_dcf_fits") is False
    first = {"risk": (("risk", lambda a: _debt(a, lender)),)}
    extra = {"company": (("broad_analysis", lambda a: _profile(a, symbol)),), "now": now}
    return [
        (
            question,
            _section(
                results, question, (*first.get(question, ()), *parts, *extra.get(question, ()))
            ),
        )
        for question, parts in _SECTIONS.items()
    ]


def fund_questions(results: Results) -> list[tuple[str, list[Sentence]]]:
    """A fund has no business of its own: only "what is happening now" applies."""
    now = (*_SECTIONS["now"], ("market_scanner", _sma))
    text = "השאלה הזאת לא רלוונטית לקרן, כי אין לה עסק משלה."
    return [
        (
            question,
            (
                _section(results, question, now)
                if question == "now"
                else [Sentence(f"fund.{question}", None, None, "no_data", text, ())]
            ),
        )
        for question in QUESTION_IDS
    ]


def _section(
    results: Results,
    question: str,
    parts: tuple[tuple[str, Callable[[_Agent], list[Sentence]]], ...],
) -> list[Sentence]:
    found: list[Sentence] = []
    for name, body in parts:
        for sentence in _agent(results, question, name, body):
            if sentence.id not in {s.id for s in found}:  # one "not run" line per agent
                found.append(sentence)
    return found
