import { English } from "@/components/ui/bidi"
import { GLOSSARY, type Term } from "@/lib/i18n/glossary"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import type { Question, Sentence } from "@/types/api"

import { isMeasured } from "./tone-sentence"

/** Where a figure comes from: a figure `key` of one sentence, under a glossary term. */
interface Source {
  term: Term
  sentence: string
  key: string
  /** A second count the first is out of: "3 מתוך 4" */
  of?: string
}

/** Up to three figures per question; a slot's later sources stand in when the first is missing. */
const SLOTS: Record<Question["id"], Source[][]> = {
  company: [[{ term: "marketCap", sentence: "company.profile", key: "market_cap" }]],
  business: [
    [{ term: "grossMargin", sentence: "business.gross_margin", key: "margin" }],
    [{ term: "freeCashFlowGrowth", sentence: "business.cash_flow", key: "cagr" }],
  ],
  growth: [
    [
      { term: "revenueGrowth", sentence: "growth.latest_revenue", key: "growth" },
      { term: "cagr", sentence: "growth.revenue_trend", key: "cagr" },
    ],
    [{ term: "beatRate", sentence: "growth.beats", key: "beats", of: "reports" }],
  ],
  price: [
    [{ term: "marginOfSafety", sentence: "price.margin", key: "margin" }],
    [{ term: "impliedGrowth", sentence: "price.implied_growth", key: "implied" }],
  ],
  risk: [
    [{ term: "debtToEquity", sentence: "risk.debt", key: "ratio" }],
    [{ term: "currentRatio", sentence: "risk.current_ratio", key: "ratio" }],
    [{ term: "beta", sentence: "risk.beta", key: "beta" }],
  ],
  now: [
    [{ term: "sma20Gap", sentence: "now.price_vs_average", key: "gap" }],
    [{ term: "nextReport", sentence: "now.next_report", key: "date" }],
  ],
  change_mind: [
    [{ term: "distanceToLimit", sentence: "change_mind.distance", key: "distance" }],
    [{ term: "daysToReport", sentence: "change_mind.report", key: "days" }],
  ],
}

interface Shown {
  term: Term
  figure?: Sentence["figures"][number]
  total?: Sentence["figures"][number]
  missing: string
}

function shownFigures(question: Question, onlyKnown: boolean, has: (sentenceId: string) => boolean): Shown[] {
  const unfit = question.sentences.some((s) => s.id === "price.model_unfit")
  // A model that doesn't fit has one thing to say in this column
  const slots = unfit ? SLOTS[question.id].slice(0, 1) : SLOTS[question.id]
  // A removed block takes its figure with it; a slot two blocks feed stays while either does
  const listed = slots.map((sources) => sources.filter((s) => has(s.sentence))).filter((s) => s.length > 0)
  const shown = listed.map((sources): Shown => {
    for (const source of sources) {
      const figures = question.sentences.find((s) => s.id === source.sentence)?.figures
      const figure = figures?.find((f) => f.key === source.key)
      const total = figures?.find((f) => f.key === source.of)
      if (figure) return { term: source.term, figure, total, missing: "" }
    }
    return { term: sources[0]!.term, missing: unfit ? he.stockPage.modelUnfit : he.common.notAvailable }
  })
  // At exactly a limit, or on the report's eve, there is no such number: absent, not unknown
  return onlyKnown || question.id === "change_mind" ? shown.filter((s) => s.figure) : shown
}

/** The question's figures, repeated from its sentences so the two can't disagree. */
export function QuestionFigures({
  question,
  onlyKnown = false,
  has = () => true,
}: {
  question: Question
  onlyKnown?: boolean
  has?: (sentenceId: string) => boolean
}) {
  const shown = shownFigures(question, onlyKnown, has)
  if (shown.length === 0) return null
  return (
    <dl className="grid content-start gap-3 lg:col-start-2 lg:row-span-2 lg:row-start-1">
      {shown.map(({ term, figure, total, missing }, i) => (
        <div key={term}>
          <dt className="text-sm font-medium">
            {GLOSSARY[term].he} <English className="font-normal text-muted">{GLOSSARY[term].en}</English>
          </dt>
          <dd className={cn("leading-tight", i === 0 ? "text-3xl" : "text-xl")}>
            {figure ? (
              <>
                <bdi dir="ltr" className={isMeasured(figure) ? "font-mono whitespace-nowrap" : undefined}>
                  {figure.display}
                </bdi>
                {/* A Hebrew unit goes after the number, outside its left-to-right box */}
                {figure.unit && <span className="text-base text-ink-2"> {figure.unit}</span>}
                {total && (
                  <span className="text-base text-ink-2">
                    {" "}
                    {he.stockPage.outOf} <bdi dir="ltr">{total.display}</bdi>
                  </span>
                )}
              </>
            ) : (
              <span className="text-base text-ink-2">{missing}</span>
            )}
          </dd>
        </div>
      ))}
    </dl>
  )
}
