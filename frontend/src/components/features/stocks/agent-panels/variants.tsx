/**
 * The agent-specific part of a panel. Each variant parses the stored result with its
 * schema; `null` means "no variant for this payload" and the panel shows only the
 * fields every agent has.
 */
import type { ReactNode } from "react"
import type { z } from "zod"

import { English, Ltr, Original, OriginalMark, Term } from "@/components/ui/bidi"
import { formatDate, formatPercent } from "@/lib/format"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"
import { marginOfSafety, valuationFit } from "@/lib/valuation"
import {
  BroadAnalysisResultSchema,
  EarningsResultSchema,
  FinancialHistoryResultSchema,
  FundamentalsResultSchema,
  GrowthResultSchema,
  InstitutionalResultSchema,
  MarketScanResultSchema,
  MoatResultSchema,
  OutcomeReviewResultSchema,
  RiskResultSchema,
  SentimentResultSchema,
  TechnicalsResultSchema,
  ValuationResultSchema,
} from "@/types/api"

import { Metric, SignedBar } from "./metric"

const billions = (n: number) => `$${(n / 1e9).toLocaleString("en-US", { maximumFractionDigits: 1 })}B`
/** A figure for a metric: left to right inside the Hebrew page */
const figure = (text: string) => <Ltr>{text}</Ltr>
const na = () => <span className="font-sans">{he.common.notAvailable}</span>

function Valuation({ result }: { result: unknown }) {
  const parsed = ValuationResultSchema.safeParse(result)
  if (!parsed.success) return null
  const v = parsed.data
  const fit = valuationFit(v)
  if (fit === "no-value") return <p className="text-sm text-ink-2">{he.detail.noValue}</p>
  if (fit === "unfit") {
    return (
      <div className="space-y-2">
        <p className="text-sm text-ink-2">{he.detail.unfit}</p>
        <RawFigures v={v} />
      </div>
    )
  }
  return (
    <>
      {fit === "weak-fit" && (
        <p className="text-sm text-ink-2">{he.detail.weakFit}</p>
      )}
      <ValuationFigures v={v} toned={fit === "fits"} />
    </>
  )
}

export const RAW_SUMMARY = "min-h-11 cursor-pointer content-center rounded-chip text-sm text-ink-2 hover:text-ink"

export function RawCaution() {
  return <p className="text-xs text-muted">{he.detail.rawCaution}</p>
}

/** The figures of a model that doesn't fit: closed until asked for, and never coloured. */
function RawFigures({ v }: { v: z.infer<typeof ValuationResultSchema> }) {
  return (
    <details>
      <summary className={RAW_SUMMARY}>{he.detail.showRaw}</summary>
      <div className="mt-3 flex flex-col gap-3">
        <ValuationFigures v={v} toned={false} />
        <RawCaution />
      </div>
    </details>
  )
}

/** The stored valuation's raw figures, only when the panels would call its model unfit. */
export function UnfitFigures({ result }: { result: unknown }) {
  const parsed = ValuationResultSchema.safeParse(result)
  if (!parsed.success || valuationFit(parsed.data) !== "unfit") return null
  return <RawFigures v={parsed.data} />
}

/** The model's figures; `toned` colours them as gain / loss, only for a model that fits. */
function ValuationFigures({ v, toned }: { v: z.infer<typeof ValuationResultSchema>; toned: boolean }) {
  const scenarios = (["bear", "base", "bull"] as const).filter((k) => typeof v.dcf[k] === "number" && v.dcf[k]! > 0)
  const values = [...scenarios.map((k) => v.dcf[k]!), v.market_cap].filter((n) => n > 0)
  const max = Math.max(...values)
  const margin = marginOfSafety(v)
  const priced = v.market_cap > 0 // without it there is nothing to colour against
  const tone = (good: boolean) => (toned && priced ? (good ? "ok" : "bad") : undefined)
  return (
    <>
      <dl className="grid grid-cols-2 gap-3">
        <Metric
          label={<Term name="marginOfSafety" />}
          hint={he.detail.marginHint}
          value={margin === null ? na() : figure(formatPercent(margin * 100))}
          tone={margin === null ? undefined : tone(margin >= 0)}
        />
        <Metric label={he.detail.intrinsic} hint={he.detail.intrinsicHint} value={figure(billions(v.avg_intrinsic_value))} />
        {typeof v.implied_growth === "number" && typeof v.growth_rate === "number" && (
          <Metric
            label={he.detail.priced}
            hint={he.detail.pricedHint}
            value={
              <>
                {figure(formatPercent(v.implied_growth * 100))} <span className="font-sans">{he.detail.versus}</span>{" "}
                {figure(formatPercent(v.growth_rate * 100))}
              </>
            }
            tone={tone(v.implied_growth <= v.growth_rate)}
          />
        )}
      </dl>
      {scenarios.length > 0 && max > 0 && (
        <div className="space-y-1.5" role="group" aria-label={he.detail.dcf}>
          {scenarios.map((k) => (
            <div key={k} className="grid grid-cols-[3rem_1fr_4.5rem] items-center gap-2 text-xs">
              <span className="text-muted">{he.detail.scenarios[k]}</span>
              <div className="h-1.5 rounded-full bg-paper-3" aria-hidden>
                <div
                  className={cn("h-full rounded-full", !toned || !priced ? "bg-muted" : v.dcf[k]! >= v.market_cap ? "bg-ok" : "bg-bad")}
                  style={{ width: `${(v.dcf[k]! / max) * 100}%` }}
                />
              </div>
              <span className="text-end"><Ltr className="font-mono">{billions(v.dcf[k]!)}</Ltr></span>
            </div>
          ))}
          <div className="grid grid-cols-[3rem_1fr_4.5rem] items-center gap-2 text-xs">
            <span className="text-muted">{he.detail.market}</span>
            <div className="h-1.5 rounded-full bg-paper-3" aria-hidden>
              <div className="h-full rounded-full bg-ink-2" style={{ width: `${(v.market_cap / max) * 100}%` }} />
            </div>
            <span className="text-end">
              {priced ? <Ltr className="font-mono">{billions(v.market_cap)}</Ltr> : na()}
            </span>
          </div>
        </div>
      )}
    </>
  )
}

function Technicals({ result }: { result: unknown }) {
  const parsed = TechnicalsResultSchema.safeParse(result)
  if (!parsed.success) return null
  const t = parsed.data
  return (
    <div className="space-y-1.5" role="group" aria-label={he.detail.strategies}>
      {Object.entries(t.strategies).map(([name, value]) => (
        <SignedBar key={name} label={he.names.strategy(name)} value={value} />
      ))}
      <div className="border-t border-rule pt-1.5">
        <SignedBar label={he.names.strategy("composite")} value={t.composite} />
      </div>
    </div>
  )
}

function Fundamentals({ result }: { result: unknown }) {
  const parsed = FundamentalsResultSchema.safeParse(result)
  if (!parsed.success) return null
  return (
    <ul className="space-y-1 text-xs" aria-label={he.detail.factors}>
      <li>
        <OriginalMark />
      </li>
      {parsed.data.factors.map((f) => (
        <li key={f.name} className="flex items-baseline gap-2">
          <span
            role="img"
            aria-label={he.names.signal(f.signal)}
            className={cn("font-mono", f.signal === "bullish" ? "text-ok" : f.signal === "bearish" ? "text-bad" : "text-muted")}
          >
            {f.signal === "bullish" ? "✓" : f.signal === "bearish" ? "✗" : "○"}
          </span>
          <span className="text-ink-2">{he.names.factor(f.name)}</span>
          {/* The figures behind the mark, as the backend wrote them */}
          <span lang="en" dir="ltr" className="me-auto min-w-0 truncate text-muted">
            {f.detail}
          </span>
        </li>
      ))}
    </ul>
  )
}

function Earnings({ result }: { result: unknown }) {
  const parsed = EarningsResultSchema.safeParse(result)
  if (!parsed.success) return null
  const e = parsed.data
  return (
    <dl className="grid grid-cols-3 gap-3">
      <Metric
        label={he.detail.beatRate}
        hint={he.detail.beatHint(e.quarters_analyzed)}
        value={figure(`${Math.round(e.beat_rate * 100)}%`)}
        tone={e.beat_rate >= 0.5 ? "ok" : "bad"}
      />
      <Metric label={he.detail.surprise} hint={he.detail.surpriseHint} value={figure(formatPercent(e.avg_surprise_pct))} />
      <Metric
        label={he.detail.nextReport}
        hint={he.detail.nextReportHint}
        value={nextReport(e.next_earnings)}
      />
    </dl>
  )
}

/** The backend sends a date, or a word such as "Unknown" */
function nextReport(value: string): ReactNode {
  if (/^\d{4}-\d{2}-\d{2}/.test(value)) return figure(formatDate(value))
  return value === "Unknown" ? na() : <English>{value}</English>
}

function Risk({ result }: { result: unknown }) {
  const parsed = RiskResultSchema.safeParse(result)
  if (!parsed.success) return null
  const r = parsed.data
  return (
    <dl className="grid grid-cols-3 gap-3">
      <Metric
        label={<Term name="debtToEquity" />}
        hint={he.detail.debtHint}
        value={r.debt_to_equity != null ? figure(r.debt_to_equity.toFixed(2)) : na()}
        tone={r.debt_to_equity != null && r.debt_to_equity > 3 ? "bad" : undefined}
      />
      <Metric
        label={<Term name="currentRatio" />}
        hint={he.detail.currentHint}
        value={r.current_ratio != null ? figure(r.current_ratio.toFixed(2)) : na()}
        tone={r.current_ratio == null ? undefined : r.current_ratio >= 1.5 ? "ok" : r.current_ratio < 1 ? "bad" : undefined}
      />
      <Metric label={<Term name="beta" />} hint={he.detail.betaHint} value={r.beta != null ? figure(r.beta.toFixed(2)) : na()} />
    </dl>
  )
}

function Sentiment({ result }: { result: unknown }) {
  const parsed = SentimentResultSchema.safeParse(result)
  if (!parsed.success) return null
  const s = parsed.data
  return (
    <dl className="grid grid-cols-2 gap-3">
      {(["insider", "news"] as const).map((k) => (
        <Metric
          key={k}
          label={
            <>
              {k === "insider" ? he.detail.insider : he.detail.news} <Ltr>{k === "insider" ? "(30%)" : "(70%)"}</Ltr>
            </>
          }
          hint={<Original by="provider">{s[k].detail}</Original>}
          value={
            <>
              <span className="font-sans">{he.names.signal(s[k].signal)}</span> {figure(`${Math.round(s[k].confidence)}%`)}
            </>
          }
          tone={s[k].signal === "bullish" ? "ok" : s[k].signal === "bearish" ? "bad" : undefined}
        />
      ))}
    </dl>
  )
}

/** 0.157 → "15.7%": a share, not a change, so no sign */
const share = (fraction: number | null) => (fraction == null ? na() : figure(`${(fraction * 100).toFixed(1)}%`))
const signTone = (n: number): "ok" | "bad" => (n >= 0 ? "ok" : "bad")

function FinancialHistory({ result }: { result: unknown }) {
  const parsed = FinancialHistoryResultSchema.safeParse(result)
  if (!parsed.success) return null
  const f = parsed.data
  const rows = [
    ["revenue", he.detail.revenue, f.revenue_cagr, he.detail.revenueWhat],
    ["netIncome", he.detail.netIncome, f.net_income_cagr, he.detail.netIncomeWhat],
    ["fcf", <Term key="fcf" name="freeCashFlow" />, f.fcf_cagr, he.detail.fcfWhat],
  ] as const
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted">
        <Term name="cagr" />
      </p>
      <dl className="grid grid-cols-3 gap-3">
        {rows.map(([key, label, value, what]) => (
          <Metric
            key={key}
            label={label}
            hint={he.detail.cagrHint(what)}
            value={
              value == null ? (
                na()
              ) : (
                <>
                  {figure(formatPercent(value * 100))} <span className="font-sans text-xs">{he.detail.perYear}</span>
                </>
              )
            }
            tone={value == null ? undefined : signTone(value)}
          />
        ))}
      </dl>
    </div>
  )
}

function Moat({ result }: { result: unknown }) {
  const parsed = MoatResultSchema.safeParse(result)
  if (!parsed.success) return null
  const m = parsed.data
  const swing = Math.sqrt(Math.max(0, m.gross_margin_variance)) * 100
  return (
    <>
      <dl className="grid grid-cols-3 gap-3">
        <Metric
          label={he.detail.grossMargin}
          hint={he.detail.grossMarginHint}
          value={share(m.avg_gross_margin)}
        />
        <Metric
          label={he.detail.swing}
          hint={he.detail.swingHint}
          value={
            <>
              {figure(`±${swing.toFixed(1)}`)} <span className="font-sans text-xs">{he.detail.points}</span>
            </>
          }
        />
        <Metric
          label={he.detail.intangibles}
          hint={he.detail.intangiblesHint}
          value={share(m.intangibles_pct)}
        />
      </dl>
      {m.moat_keywords.length > 0 && <Chips label={he.detail.moatSources} items={m.moat_keywords} />}
    </>
  )
}

function Institutional({ result }: { result: unknown }) {
  const parsed = InstitutionalResultSchema.safeParse(result)
  if (!parsed.success) return null
  const i = parsed.data
  const change = i.net_share_change
  return (
    <dl className="grid grid-cols-3 gap-3">
      <Metric
        label={he.detail.heldByFunds}
        hint={he.detail.heldHint}
        value={share(i.institutional_pct)}
      />
      <Metric
        label={he.detail.top5}
        hint={he.detail.top5Hint}
        value={share(i.top5_concentration)}
      />
      <Metric
        label={he.detail.lastQuarter}
        hint={he.detail.lastQuarterHint}
        value={
          change == null ? (
            na()
          ) : (
            <>
              {figure(`${change >= 0 ? "+" : "−"}${compact(Math.abs(change))}`)}{" "}
              <span className="font-sans text-xs">{he.detail.shares}</span>
            </>
          )
        }
        tone={change == null || change === 0 ? undefined : signTone(change)}
      />
    </dl>
  )
}

function Growth({ result }: { result: unknown }) {
  const parsed = GrowthResultSchema.safeParse(result)
  if (!parsed.success) return null
  const g = parsed.data
  const source = g.transcript_available
    ? he.detail.call
    : g.earnings_release_used
      ? he.detail.release
      : he.common.none
  return (
    <dl className="grid grid-cols-2 gap-3">
      <Metric
        label={he.detail.coverage}
        hint={he.detail.coverageHint}
        value={g.analyst_coverage}
      />
      <Metric
        label={he.detail.words}
        hint={he.detail.wordsHint}
        value={<span className="font-sans">{source}</span>}
      />
    </dl>
  )
}

function BroadAnalysis({ result }: { result: unknown }) {
  const parsed = BroadAnalysisResultSchema.safeParse(result)
  if (!parsed.success) return null
  const b = parsed.data
  return (
    <dl className="grid grid-cols-2 gap-3">
      <Metric
        label={he.detail.industry}
        hint={
          <>
            {he.detail.sector}: <English>{b.sector}</English>
          </>
        }
        value={
          <span className="font-sans">
            <English>{b.industry}</English> <OriginalMark by="provider" />
          </span>
        }
      />
      <Metric
        label={he.detail.marketCap}
        hint={he.detail.marketCapHint}
        value={b.market_cap_b == null ? na() : figure(billions(b.market_cap_b * 1e9))}
      />
    </dl>
  )
}

function MarketScanner({ result }: { result: unknown }) {
  const parsed = MarketScanResultSchema.safeParse(result)
  if (!parsed.success) return null
  const s = parsed.data
  const vsAverage = s.metrics.price_vs_sma20_pct
  return (
    <>
      <dl className="grid grid-cols-2 gap-3">
        <Metric
          label={he.detail.shortRisk}
          hint={he.detail.shortRiskHint}
          value={<span className="font-sans">{he.names.riskLevel(s.risk_level)}</span>}
          tone={s.risk_level === "low" ? "ok" : s.risk_level === "high" ? "bad" : undefined}
        />
        {typeof vsAverage === "number" && (
          <Metric
            label={he.detail.vsAverage}
            hint={he.detail.vsAverageHint}
            value={figure(formatPercent(vsAverage))}
            tone={signTone(vsAverage)}
          />
        )}
      </dl>
      {s.observations.length > 0 && <Notes items={s.observations} />}
    </>
  )
}

function OutcomeReview({ result }: { result: unknown }) {
  const parsed = OutcomeReviewResultSchema.safeParse(result)
  if (!parsed.success) return null
  const lessons = parsed.data.lessons
  if (lessons.length === 0) {
    return <p className="text-xs text-muted">{he.detail.noLessons}</p>
  }
  return (
    <ul className="space-y-2 text-xs">
      {lessons.map((l) => (
        <li key={`${l.decision_date}-${l.horizon_days}`} className="space-y-0.5">
          <p className="text-muted">
            {he.detail.lessonCall} <Ltr>{formatDate(l.decision_date)}</Ltr>, {he.names.signal(l.signal)},{" "}
            {he.detail.sessions(l.horizon_days)}:{" "}
            <Ltr className={cn("font-mono", l.alpha >= 0 ? "text-ok" : "text-bad")}>{formatPercent(l.alpha * 100)}</Ltr>{" "}
            {he.detail.versus} <Ltr>{l.benchmark}</Ltr>
          </p>
          <Original by="model">{l.text}</Original>
        </li>
      ))}
    </ul>
  )
}

/** Words quoted from the filings: the provider's English */
function Chips({ label, items }: { label: string; items: string[] }) {
  return (
    <div className="space-y-1">
      <OriginalMark by="provider" />
      <ul aria-label={label} lang="en" dir="ltr" className="flex w-fit max-w-full flex-wrap gap-1.5">
        {items.map((item) => (
          <li key={item} className="rounded-chip bg-paper-3 px-1.5 py-0.5 text-xs text-ink-2">
            {item}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Notes({ items }: { items: string[] }) {
  return (
    <Original by="model">
      <ul className="list-disc space-y-0.5 ps-4 text-xs marker:text-muted">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </Original>
  )
}

const compact = (n: number) => n.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 })

const VARIANTS: Record<string, (props: { result: unknown }) => ReactNode> = {
  valuation: Valuation,
  technicals: Technicals,
  fundamentals: Fundamentals,
  earnings: Earnings,
  risk: Risk,
  sentiment: Sentiment,
  financial_history: FinancialHistory,
  moat: Moat,
  institutional: Institutional,
  growth: Growth,
  broad_analysis: BroadAnalysis,
  market_scanner: MarketScanner,
  outcome_review: OutcomeReview,
}

export function AgentDetail({ agent, result }: { agent: string; result: unknown }) {
  const Variant = VARIANTS[agent]
  return Variant ? <Variant result={result} /> : null
}
