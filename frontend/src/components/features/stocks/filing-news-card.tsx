"use client"

import { useState } from "react"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { Ltr, OriginalMark } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { formatDate } from "@/lib/format"
import { useSymbolFilingNews } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import type { FilingNewsLine, SymbolFilingNews } from "@/types/api"

const SHOWN = 5

/** What the company filed with the SEC since its annual report. For reading only: no agent sees it. */
export function FilingNewsCard({ symbol }: { symbol: string }) {
  const { data, isPending, isError, error } = useSymbolFilingNews(symbol)
  if (data?.status === "off") return null

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {he.filing.title}
          {data?.status === "out_of_date" && (
            <span className="rounded-chip border border-accent/40 bg-accent-soft px-1.5 py-0.5 text-xs text-accent">
              {he.filing.outOfDate}
            </span>
          )}
        </CardTitle>
        {data?.since && (
          <CardDescription>
            {he.filing.filed} <Ltr>{formatDate(data.since)}</Ltr>.
            {data.checked_at && (
              <>
                {" "}
                {he.filing.checked} <Ltr>{formatDate(data.checked_at)}</Ltr>.
              </>
            )}
            {data.status === "out_of_date" && ` ${he.filing.filedAgain(symbol)}`}
          </CardDescription>
        )}
      </CardHeader>
      <CardContent className="px-0">
        {isPending ? (
          <Loading label={he.filing.loading} className="h-32" />
        ) : isError ? (
          <LoadError what={he.filing.what} error={error} />
        ) : (
          <Body news={data} />
        )}
      </CardContent>
    </Card>
  )
}

function Body({ news }: { news: SymbolFilingNews }) {
  const [all, setAll] = useState(false)
  if (news.status === "not_covered") {
    return <Empty>{he.filing.notCovered(news.symbol)}</Empty>
  }
  if (news.status === "not_prepared") {
    return <Empty>{he.filing.notPrepared(news.symbol)}</Empty>
  }
  return (
    <div className="space-y-4">
      {news.lines.length === 0 ? (
        <Empty>{he.filing.none}</Empty>
      ) : (
        <div className="space-y-2">
          <div className="px-6">
            <OriginalMark by="model" />
          </div>
          <ul aria-label={he.filing.list} className="divide-y divide-rule border-y border-rule">
            {(all ? news.lines : news.lines.slice(0, SHOWN)).map((line) => (
              <Line key={`${line.date} ${line.text}`} line={line} />
            ))}
          </ul>
        </div>
      )}
      {news.lines.length > SHOWN && (
        <div className="px-6">
          <Button variant="outline" size="sm" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? he.filing.fewer : he.filing.all(news.lines.length)}
          </Button>
        </div>
      )}
      <p className="px-6 text-xs text-muted">
        {news.unconfirmed > 0 && `${he.filing.unconfirmed(news.unconfirmed)} `}
        {he.filing.caveat}
      </p>
    </div>
  )
}

function Line({ line }: { line: FilingNewsLine }) {
  const source = `${line.form}, ${formatDate(line.date)}`
  const shown = <Ltr>{source}</Ltr>
  return (
    <li className="space-y-1.5 px-6 py-3 text-sm">
      <p lang="en" dir="ltr" className="w-fit max-w-[70ch] wrap-anywhere text-ink-2">
        {line.text}
      </p>
      <div className="text-xs text-muted">
        {line.url ? (
          <a
            href={line.url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={he.filing.open(source)}
            className="underline decoration-control underline-offset-4 hover:text-ink"
          >
            {shown}
          </a>
        ) : (
          shown
        )}
        {line.quotes.length > 0 && (
          <details className="mt-1.5">
            <summary className="cursor-pointer hover:text-ink">
              {he.filing.quote} <OriginalMark by="provider" />
            </summary>
            {line.quotes.map((quote) => (
              <blockquote key={quote} lang="en" dir="ltr" className="mt-2 w-fit max-w-[70ch] wrap-anywhere border-s border-rule-2 ps-3 text-ink-2">
                {quote}
              </blockquote>
            ))}
          </details>
        )}
      </div>
    </li>
  )
}
