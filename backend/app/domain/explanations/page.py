"""Everything /symbols/{symbol}/explanations says: the call, the questions, the disclaimer."""

from dataclasses import dataclass
from datetime import date

from app.domain.assets import is_fund
from app.domain.explanations.call import call_sentence
from app.domain.explanations.change_mind import QUESTION as CHANGE_MIND
from app.domain.explanations.change_mind import change_mind
from app.domain.explanations.questions import (
    Results,
    StoredResult,
    company_questions,
    fund_questions,
)
from app.domain.explanations.sentence import Sentence, number

DISCLAIMER = (
    "זהו ניתוח אוטומטי למידע בלבד, ולא ייעוץ השקעות. "
    "בכל השקעה יש סיכון, כולל הפסד של הכסף שהושקע. "
    "תוצאות העבר לא מלמדות בוודאות על העתיד."
)


@dataclass(frozen=True)
class Question:
    id: str
    sentences: list[Sentence]


@dataclass(frozen=True)
class Explanations:
    symbol: str
    run_date: date  # of the recommendation; without one, of the newest result
    call: Sentence
    disclaimer: str
    questions: list[Question]


def explain_symbol(symbol: str, results: Results, today: date) -> Explanations:
    """`results`: each agent's latest stored result for the symbol; at least one."""
    recommendation = results.get("recommendation")
    newest = max(stored.run_date for stored in results.values())
    if _is_stored_fund(results.get("market_scanner")):
        run_date = newest
        text = "לקרן אין קריאה. קרן מחזיקה ניירות ערך רבים, ואין לה דוחות או עסק משלה לנתח."
        call = Sentence("call.fund", None, None, "no_data", text, ())
        questions = fund_questions(results)
    else:
        run_date = recommendation.run_date if recommendation else newest
        call = _call(recommendation)
        questions = [
            (question, change_mind(results, today) if question == CHANGE_MIND else said)
            for question, said in company_questions(symbol, results, today)
        ]
    return Explanations(
        symbol, run_date, call, DISCLAIMER, [Question(qid, said) for qid, said in questions]
    )


def _is_stored_fund(scan: StoredResult | None) -> bool:
    """The kind of security is only known from what the daily market scan stored."""
    evidence = scan.result.get("evidence") if scan else None
    if not isinstance(evidence, dict):
        return False  # stored before the kind was kept: unknown, so not guessed
    return is_fund({"quoteType": evidence.get("quote_type")})


def _call(recommendation: StoredResult | None) -> Sentence:
    if recommendation is None:
        text = "אין עדיין קריאה למניה הזאת."
        return Sentence("call.missing", "recommendation", None, "no_data", text, ())
    result = recommendation.result
    compliance = result.get("compliance")
    found = call_sentence(
        action=result.get("action"),
        score=result.get("weighted_score"),
        analysts_reported=int(number(result.get("agents_available")) or 0),
        risk_override_applied=result.get("risk_override_applied") is True,
        reasoning_replaced=isinstance(compliance, dict) and compliance.get("status") == "fail",
        data_date=recommendation.data_date,
    )
    if found is not None:
        return found
    text = "אין הסבר לקריאה הזאת, כי בתוצאה השמורה חסרים הציון או הקריאה."
    return Sentence(
        "call.unavailable", "recommendation", recommendation.data_date, "no_data", text, ()
    )
