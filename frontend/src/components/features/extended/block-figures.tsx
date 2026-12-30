"use client"

/**
 * The figures of each block, by inventory id. Each entry reads only its own block's
 * fields, so a block can be drawn anywhere (T-43). Stored evidence is drawn by the
 * tables, charts and lists under evidence/.
 */
import type { ReactNode } from "react"
import { z } from "zod"

import { SignedBar } from "@/components/features/stocks/agent-panels/metric"
import { RAW_SUMMARY, RawCaution } from "@/components/features/stocks/agent-panels/variants"
import { Breakdown, RecommendationCard } from "@/components/features/stocks/recommendation-card"
import { SignalText } from "@/components/features/stocks/signal-text"
import { English, Ltr, Original, OriginalMark, Term } from "@/components/ui/bidi"
import { formatPercent } from "@/lib/format"
import { EVIDENCE, FIELDS, WORDS } from "@/lib/i18n/blocks"
import { he } from "@/lib/i18n/he"
import { valuationFit } from "@/lib/valuation"
import { ContributionSchema, ValuationResultSchema } from "@/types/api"

import { Documents, Estimates, Headlines, Holders, InsiderTrades, OwnershipTrend, Quarters } from "./evidence/lists"
import { YearSeries } from "./evidence/series"
import { at, Figures, none, num, record, rowsAt, show, words, type Result } from "./values"

interface Context {
  result: Result
  symbol: string
  /** The block's own title, which names its tables */
  title: string
}

interface Entry {
  draw: (context: Context) => ReactNode
  /** Who wrote the English among the figures, when there is some; "system": our own code */
  by?: "model" | "provider" | "system"
  /** Takes the whole row of the grid */
  wide?: boolean
}

const lookup = <T extends Record<string, string>>(map: T) => (key: string): string | undefined =>
  Object.hasOwn(map, key) ? map[key] : undefined

const BY_RULE = (
  <>
    <Term name="confidence" /> {FIELDS.byRule}
  </>
)
const CAGR = <Term name="cagr" />

const signalWord = (key: string) => he.names.signal(key)
const signal = (v: unknown) => show.word(v, signalWord)

/** Rows of a stored list in which at least one of the fields holds something. */
function filled(result: Result, path: string, fields: string[]): Result[] {
  return rowsAt(result, path).filter((row) => fields.some((f) => num(row[f]) !== null || words(row[f]) !== null))
}

function Chips({ items }: { items: unknown }) {
  const list = Array.isArray(items) ? items.map(words).filter((w): w is string => w !== null) : null
  if (!list) return none()
  if (list.length === 0) return <p className="text-sm text-ink-2">{WORDS.noneFound}</p>
  return (
    <ul lang="en" dir="ltr" className="flex w-fit max-w-full flex-wrap gap-1.5">
      {list.map((item, i) => (
        <li key={i} className="rounded-chip bg-paper-3 px-1.5 py-0.5 text-sm wrap-anywhere text-ink-2">
          {item}
        </li>
      ))}
    </ul>
  )
}

function Note({ text }: { text?: string }) {
  return text ? <p className="text-xs text-muted">{text}</p> : null
}

/** The model's own figures. When the model doesn't fit they stay closed, with a caution. */
function Valuation({ result, rows, note }: { result: Result; rows: [ReactNode, ReactNode][]; note?: string }) {
  const parsed = ValuationResultSchema.safeParse(result)
  const fit = parsed.success ? valuationFit(parsed.data) : "fits"
  if (fit === "unfit") {
    return (
      <div className="space-y-1">
        <p className="text-sm text-ink-2">{he.detail.unfit}</p>
        <details>
          <summary className={RAW_SUMMARY}>{he.detail.showRaw}</summary>
          <div className="space-y-2">
            <Figures rows={rows} />
            <Note text={note} />
            <RawCaution />
          </div>
        </details>
      </div>
    )
  }
  return (
    <div className="space-y-2">
      <Figures rows={rows} />
      <Note text={note} />
      {fit === "weak-fit" && <p className="text-sm text-ink-2">{he.detail.weakFit}</p>}
    </div>
  )
}

const DETAIL = (part: "insider" | "news"): Entry => ({
  by: "system",
  draw: ({ result }) => (
    <Figures
      rows={[
        [FIELDS.signal, signal(at(result, `${part}.signal`))],
        [<Term key="c" name="confidence" />, orConfidence(at(result, `${part}.confidence`))],
        [FIELDS.detail, show.outside(at(result, `${part}.detail`))],
      ]}
    />
  ),
})

function orConfidence(v: unknown): ReactNode {
  const n = num(v)
  return n === null ? none() : <Ltr className="font-mono">{`${Math.round(n)}%`}</Ltr>
}

function Factors({ result }: { result: Result }) {
  const factors = filled(result, "factors", ["name", "detail"])
  if (factors.length === 0) return none()
  return (
    <ul className="space-y-1">
      {factors.map((f, i) => (
        <li key={i} className="flex flex-wrap items-baseline gap-x-3">
          <span className="min-w-0 text-sm wrap-anywhere">{he.names.factor(words(f.name) ?? "")}</span>
          <span className="text-sm">
            <SignalText signal={words(f.signal) ?? "missing"} />
          </span>
          <span lang="en" dir="ltr" className="min-w-0 text-sm wrap-anywhere text-muted">
            {words(f.detail)}
          </span>
        </li>
      ))}
    </ul>
  )
}

function Strategies({ result }: { result: Result }) {
  const strategies = Object.entries(record(result.strategies)).flatMap(([name, value]) => {
    const n = num(value)
    return n === null ? [] : [{ name, value: n }]
  })
  return (
    <div className="space-y-2">
      {strategies.length === 0 ? (
        none()
      ) : (
        <div className="space-y-1">
          {strategies.map(({ name, value }) => (
            <SignedBar key={name} label={he.names.strategy(name)} value={value} />
          ))}
        </div>
      )}
      <Figures rows={[[FIELDS.ruleSignal, signal(at(result, "evidence.rule_signal"))]]} />
    </div>
  )
}

export function Lessons({ result }: { result: Result }) {
  const lessons = rowsAt(result, "lessons")
  if (lessons.length === 0) return <p className="text-sm text-ink-2">{he.detail.noLessons}</p>
  return (
    <ul className="space-y-3">
      {lessons.map((lesson, i) => {
        const horizon = num(lesson.horizon_days)
        const benchmark = words(lesson.benchmark)
        const alpha = num(lesson.alpha)
        const raw = num(lesson.raw_return)
        const confidence = num(lesson.confidence)
        const text = words(lesson.text)
        return (
          <li key={i} className="space-y-1">
            <p className="text-sm text-muted">
              {he.detail.lessonCall} {show.date(lesson.decision_date)}, {signal(lesson.signal)}
              {confidence !== null && <>, <Term name="confidence" /> <Ltr>{`${Math.round(confidence)}%`}</Ltr></>}
              {horizon !== null && <>, {he.detail.sessions(horizon)}</>}
              {raw !== null && <>: <Ltr className="font-mono">{formatPercent(raw * 100)}</Ltr></>}
              {alpha !== null && benchmark && (
                <>
                  , <Term name="alpha" /> <Ltr className="font-mono">{formatPercent(alpha * 100)}</Ltr> {he.detail.versus}{" "}
                  <Term name="benchmark" /> <English className="wrap-anywhere">{benchmark}</English>
                </>
              )}
              {typeof lesson.hit === "boolean" && <>, {lesson.hit ? he.outcomes.hit : he.outcomes.miss}</>}
            </p>
            {text && <Original by="model">{text}</Original>}
          </li>
        )
      })}
    </ul>
  )
}

function ScoreBreakdown({ result }: { result: Result }) {
  const parsed = z.array(ContributionSchema).safeParse(result.agent_breakdown)
  if (!parsed.success) return <p className="text-sm text-ink-2">{he.extended.badShape}</p>
  const missing = Array.isArray(result.agents_missing)
    ? result.agents_missing.filter((a): a is string => typeof a === "string")
    : []
  return (
    <div className="space-y-4">
      <Breakdown agent_breakdown={parsed.data} agents_missing={missing} weighted_score={num(result.weighted_score)} />
    </div>
  )
}

function Call({ result, symbol }: Context) {
  return (
    <div className="space-y-3">
      <Figures rows={[[FIELDS.reported, show.number(result.agents_available)]]} />
      {/* The call, the score and the reason: the recommendation's own card */}
      <RecommendationCard symbol={symbol} breakdown={false} />
    </div>
  )
}

export const BLOCK_FIGURES: Readonly<Record<string, Entry | undefined>> = {
  "broad_analysis.name": {
    by: "provider",
    draw: ({ result }) => <Figures rows={[[FIELDS.company, show.outside(result.company_name)]]} />,
  },
  "broad_analysis.profile": {
    by: "provider",
    draw: ({ result }) => {
      const cap = num(result.market_cap_b, true)
      return (
        <Figures
          rows={[
            [FIELDS.marketCap, show.money(cap === null ? null : cap * 1e9)],
            [FIELDS.industry, show.outside(result.industry)],
            [FIELDS.sector, show.outside(result.sector)],
          ]}
        />
      )
    },
  },
  "broad_analysis.description": {
    by: "provider",
    wide: true,
    draw: ({ result }) => {
      const text = words(at(result, "evidence.description"))
      return text ? (
        <p lang="en" dir="ltr" className="w-fit max-w-[70ch] text-sm wrap-anywhere text-ink-2">
          {text}
        </p>
      ) : (
        none()
      )
    },
  },
  "broad_analysis.company_facts": {
    by: "provider",
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.ceo, show.outside(at(result, "evidence.ceo"))],
          [FIELDS.employees, show.number(at(result, "evidence.employees"))],
          [FIELDS.ipo, show.date(at(result, "evidence.ipo_date"))],
        ]}
      />
    ),
  },
  "moat.gross_margin": {
    draw: ({ result }) => <Figures rows={[[FIELDS.average, show.share(result.avg_gross_margin, true)]]} />,
  },
  "moat.margin_stability": {
    draw: ({ result }) => {
      const variance = num(result.gross_margin_variance, true)
      return (
        <Figures rows={[[FIELDS.swing, show.number(variance === null ? null : Math.sqrt(Math.max(0, variance)) * 100)]]} />
      )
    },
  },
  "moat.intangibles": {
    draw: ({ result }) => <Figures rows={[[FIELDS.share, show.share(result.intangibles_pct)]]} />,
  },
  "moat.keywords": {
    by: "system",
    draw: ({ result }) => (
      <div className="space-y-1">
        <p className="text-sm text-muted">
          <Term name="moat" />
        </p>
        <Chips items={result.moat_keywords} />
      </div>
    ),
  },
  "financial_history.fcf_growth": {
    draw: ({ result }) => <Figures rows={[[<><Term name="freeCashFlow" />, <Term name="cagr" /></>, show.change(result.fcf_cagr)]]} />,
  },
  "financial_history.income_statement": {
    wide: true,
    draw: ({ result, title }) => (
      <YearSeries
        result={result}
        title={title}
        measures={[
        { key: "revenue", name: FIELDS.revenue, kind: "money", scale: "money" },
        { key: "gross_profit", name: FIELDS.grossProfit, kind: "money", scale: "money" },
        { key: "net_income", name: FIELDS.netIncome, kind: "money", scale: "money" },
        { key: "ebitda", name: FIELDS.ebitda, kind: "money", scale: "money" },
        ]}
      />
    ),
  },
  "financial_history.balance_sheet": {
    wide: true,
    draw: ({ result, title }) => (
      <YearSeries
        result={result}
        title={title}
        measures={[
        { key: "total_debt", name: FIELDS.debt, kind: "money", scale: "money" },
        { key: "cash", name: FIELDS.cash, kind: "money", scale: "money" },
        { key: "equity", name: FIELDS.equity, kind: "money", scale: "money" },
        ]}
      />
    ),
  },
  "financial_history.cash_flows": {
    wide: true,
    draw: ({ result, title }) => (
      <YearSeries
        result={result}
        title={title}
        measures={[
        { key: "operating_cash_flow", name: FIELDS.operating, kind: "money", scale: "money" },
        { key: "capex", name: FIELDS.capex, kind: "money", scale: "money" },
        { key: "free_cash_flow", name: FIELDS.freeCash, term: "freeCashFlow", kind: "money", scale: "money" },
        ]}
      />
    ),
  },
  "financial_history.margins": {
    wide: true,
    draw: ({ result, title }) => (
      <YearSeries
        result={result}
        title={title}
        measures={[
        { key: "gross_margin", name: FIELDS.grossMargin, kind: "share", scale: "margin" },
        { key: "operating_margin", name: FIELDS.operatingMargin, kind: "share", scale: "margin" },
        { key: "net_margin", name: FIELDS.netMargin, kind: "share", scale: "margin" },
        { key: "return_on_equity", name: FIELDS.roe, kind: "share", scale: "return" },
        ]}
      />
    ),
  },
  "fundamentals.factors": { by: "system", draw: ({ result }) => <Factors result={result} /> },
  "fundamentals.vote": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.majority, signal(at(result, "evidence.majority"))],
          [FIELDS.agreeing, show.number(at(result, "evidence.agreeing"))],
          [BY_RULE, orConfidence(at(result, "evidence.base_confidence"))],
        ]}
      />
    ),
  },
  "growth.latest_revenue": {
    draw: ({ result }) => {
      const latest = rowsAt(result, "evidence.revenue_growth")
        .filter((row) => num(row.growth) !== null)
        .sort((a, b) => String(b.year).localeCompare(String(a.year)))[0]
      return (
        <Figures
          rows={[
            [FIELDS.growth, show.change(latest?.growth)],
            [FIELDS.year, show.outside(latest?.year)],
          ]}
        />
      )
    },
  },
  "financial_history.revenue_growth": {
    draw: ({ result }) => <Figures rows={[[CAGR, show.change(result.revenue_cagr)]]} />,
  },
  "financial_history.net_income_growth": {
    draw: ({ result }) => <Figures rows={[[CAGR, show.change(result.net_income_cagr)]]} />,
  },
  "growth.estimates": {
    draw: ({ result, title }) => (
      <div className="space-y-2">
        <Figures rows={[[FIELDS.analysts, show.number(result.analyst_coverage, true)]]} />
        <Estimates result={result} title={title} />
      </div>
    ),
  },
  "growth.documents": {
    by: "system",
    draw: ({ result }) => (
      <div className="space-y-2">
        <Figures
          rows={[
            [FIELDS.call, show.flag(result.transcript_available)],
            [FIELDS.release, show.flag(result.earnings_release_used)],
          ]}
        />
        <Documents result={result} />
      </div>
    ),
  },
  "earnings.beats": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.reports, show.number(result.quarters_analyzed, true)],
          [FIELDS.beatRate, show.share(result.beat_rate)],
        ]}
      />
    ),
  },
  "earnings.surprises": {
    draw: ({ result, title }) => (
      <div className="space-y-2">
        <Figures rows={[[FIELDS.surprise, show.percent(result.avg_surprise_pct)]]} />
        <Quarters result={result} title={title} />
      </div>
    ),
  },
  "earnings.reaction": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.day1, show.percent(result.avg_1d_return, true)],
          [FIELDS.day3, show.percent(at(result, "evidence.avg_3d_return_pct"))],
        ]}
      />
    ),
  },
  "valuation.margin_of_safety": {
    draw: ({ result }) => (
      <Valuation result={result} rows={[[<Term key="m" name="marginOfSafety" />, show.change(result.margin_of_safety)]]} />
    ),
  },
  "valuation.implied_growth": {
    draw: ({ result }) => {
      // With no revenue history the growth is the model's assumption, not the company's
      const assumed = words(result.growth_source)?.startsWith("no revenue history")
      return (
        <Valuation
          result={result}
          rows={[
            [FIELDS.implied, show.change(result.implied_growth)],
            [assumed ? FIELDS.assumedGrowth : FIELDS.actualGrowth, show.change(result.growth_rate)],
          ]}
        />
      )
    },
  },
  "valuation.intrinsic_value": {
    draw: ({ result }) => (
      <Valuation
        result={result}
        note={EVIDENCE.intrinsic}
        rows={[
          [FIELDS.intrinsic, show.amount(result.avg_intrinsic_value, true)],
          [FIELDS.market, show.money(result.market_cap, true)],
        ]}
      />
    ),
  },
  "valuation.scenarios": {
    draw: ({ result }) => (
      <Valuation
        result={result}
        note={EVIDENCE.reported}
        rows={(["bear", "base", "bull"] as const).map((k) => [FIELDS[k], show.amount(at(result, `dcf.${k}`), true)])}
      />
    ),
  },
  "valuation.methods": {
    draw: ({ result }) => (
      <div className="space-y-2">
        <Figures
          rows={[
            [FIELDS.evEbitda, show.amount(result.ev_ebitda_value, true)],
            [FIELDS.epv, show.amount(result.earnings_power_value, true)],
          ]}
        />
        <Note text={EVIDENCE.reported} />
      </div>
    ),
  },
  "valuation.assumptions": {
    draw: ({ result }) => (
      <div className="space-y-2">
        <Figures
        rows={[
          [FIELDS.growthSource, show.word(result.growth_source, lookup(WORDS.growthSources))],
          [FIELDS.discount, show.share(result.discount_rate, true)],
          [FIELDS.cashFlow, show.amount(at(result, "evidence.cash_flow"))],
          [FIELDS.cashFlowSource, show.word(at(result, "evidence.cash_flow_source"), lookup(WORDS.cashFlowSources))],
        ]}
      />
        <Note text={EVIDENCE.reported} />
      </div>
    ),
  },
  "valuation.model_fit": {
    draw: ({ result }) => <Figures rows={[[FIELDS.fits, show.flag(result.cash_flow_dcf_fits)]]} />,
  },
  "valuation.rule": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.ruleSignal, signal(at(result, "evidence.rule_signal"))],
          [BY_RULE, orConfidence(at(result, "evidence.rule_confidence"))],
        ]}
      />
    ),
  },
  "fundamentals.multiples": {
    by: "system",
    draw: ({ result }) => {
      const valuation = rowsAt(result, "factors").find((f) => f.name === "valuation")
      return <Figures rows={[[FIELDS.detail, show.outside(valuation?.detail)]]} />
    },
  },
  "risk.debt": { draw: ({ result }) => <Figures rows={[[<Term key="d" name="debtToEquity" />, show.number(result.debt_to_equity)]]} /> },
  "risk.current_ratio": {
    draw: ({ result }) => <Figures rows={[[<Term key="r" name="currentRatio" />, show.number(result.current_ratio, true)]]} />,
  },
  "risk.beta": { draw: ({ result }) => <Figures rows={[[<Term key="b" name="beta" />, show.number(result.beta, true)]]} /> },
  "risk.short_ratio": {
    draw: ({ result }) => <Figures rows={[[FIELDS.days, show.number(at(result, "evidence.short_ratio"))]]} />,
  },
  "risk.liquidity_trend": {
    by: "system",
    draw: ({ result }) => <Figures rows={[[FIELDS.trend, show.outside(at(result, "evidence.liquidity_trend"))]]} />,
  },
  "risk.keywords": { by: "system", draw: ({ result }) => <Chips items={result.risk_keywords} /> },
  "market_scanner.price": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.price, show.price(at(result, "metrics.price"))],
          [FIELDS.change, show.percent(at(result, "metrics.change_pct"))],
        ]}
      />
    ),
  },
  "market_scanner.vs_sma20": {
    draw: ({ result }) => (
      <Figures rows={[[FIELDS.vsAverage, show.percent(at(result, "metrics.price_vs_sma20_pct"))]]} />
    ),
  },
  "market_scanner.trading": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.sma20, show.price(at(result, "metrics.sma_20"))],
          [FIELDS.sma50, show.price(at(result, "metrics.sma_50"))],
          [FIELDS.volume, show.number(at(result, "metrics.volume_ratio"))],
        ]}
      />
    ),
  },
  "market_scanner.observations": {
    by: "model",
    draw: ({ result }) => (
      <div className="space-y-2">
        <Figures rows={[[FIELDS.riskLevel, show.word(result.risk_level, he.names.riskLevel)]]} />
        <Chips items={result.observations} />
      </div>
    ),
  },
  "market_scanner.multiples": {
    by: "provider",
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.marketCapScan, show.money(at(result, "evidence.market_cap"))],
          [FIELDS.trailingPe, show.number(at(result, "evidence.trailing_pe"))],
          [FIELDS.forwardPe, show.number(at(result, "evidence.forward_pe"))],
          [FIELDS.sector, show.outside(at(result, "evidence.sector"))],
        ]}
      />
    ),
  },
  "technicals.trend": { draw: ({ result }) => <Figures rows={[[FIELDS.composite, show.number(result.composite)]]} /> },
  "technicals.strategies": { draw: ({ result }) => <Strategies result={result} /> },
  "sentiment.insiders": DETAIL("insider"),
  "sentiment.news": DETAIL("news"),
  "sentiment.headlines": { by: "provider", draw: ({ result }) => <Headlines result={result} /> },
  "sentiment.insider_trades": { by: "provider", draw: ({ result }) => <InsiderTrades result={result} /> },
  "institutional.direction": {
    draw: ({ result }) => (
      <Figures rows={[[FIELDS.direction, show.word(result.direction, lookup(WORDS.directions))]]} />
    ),
  },
  "institutional.ownership": {
    draw: ({ result }) => (
      <Figures
        rows={[
          [FIELDS.held, show.share(result.institutional_pct)],
          [FIELDS.top5, show.share(result.top5_concentration)],
          [FIELDS.netChange, show.signed(result.net_share_change)],
        ]}
      />
    ),
  },
  "institutional.holders": { by: "provider", draw: ({ result }) => <Holders result={result} /> },
  "institutional.ownership_trend": { by: "provider", draw: ({ result }) => <OwnershipTrend result={result} /> },
  "earnings.next_report": {
    draw: ({ result }) => <Figures rows={[[FIELDS.nextReport, show.date(result.next_earnings)]]} />,
  },
  "recommendation.call": { wide: true, draw: (context) => <Call {...context} /> },
  "recommendation.breakdown": { wide: true, draw: ({ result }) => <ScoreBreakdown result={result} /> },
  "outcome_review.lessons": { wide: true, draw: ({ result }) => <Lessons result={result} /> },
}

/** The mark for the English among a block's figures. */
export function FiguresMark({ id }: { id: string }) {
  const by = BLOCK_FIGURES[id]?.by
  return by ? <OriginalMark by={by === "system" ? undefined : by} /> : null
}

