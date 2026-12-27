"use client"

import { useState } from "react"

import { Empty, LoadError, Loading } from "@/components/features/common/query-states"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { formatDate } from "@/lib/format"
import { useSymbolFilingNews } from "@/lib/hooks/queries"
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
          New since the annual report
          {data?.status === "out_of_date" && (
            <span className="rounded-chip border border-accent/40 bg-accent-soft px-1.5 py-0.5 text-xs text-accent">
              Out of date
            </span>
          )}
        </CardTitle>
        {data?.since && (
          <CardDescription>
            Annual report filed {formatDate(data.since)}.
            {data.checked_at && ` Last checked for new filings ${formatDate(data.checked_at)}.`}
            {data.status === "out_of_date" &&
              ` ${symbol} has filed again since this list was made, and that filing is not in it.`}
          </CardDescription>
        )}
      </CardHeader>
      <CardContent className="px-0">
        {isPending ? (
          <Loading label="Loading filing news" className="h-32" />
        ) : isError ? (
          <LoadError what="the filing news" error={error} />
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
    return <Empty>Not covered: the filings of {news.symbol} are not collected.</Empty>
  }
  if (news.status === "not_prepared") {
    return <Empty>Not prepared yet: the filings of {news.symbol} are collected but not read.</Empty>
  }
  return (
    <div className="space-y-4">
      {news.lines.length === 0 ? (
        <Empty>No confirmed news in the filings that were read.</Empty>
      ) : (
        <ul aria-label="New facts" className="divide-y divide-rule border-y border-rule">
          {(all ? news.lines : news.lines.slice(0, SHOWN)).map((line) => (
            <Line key={`${line.date} ${line.text}`} line={line} />
          ))}
        </ul>
      )}
      {news.lines.length > SHOWN && (
        <div className="px-6">
          <Button variant="outline" size="sm" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? "Show fewer" : `Show all ${news.lines.length}`}
          </Button>
        </div>
      )}
      <p className="px-6 text-xs text-muted">
        {news.unconfirmed > 0 &&
          `${news.unconfirmed} more ${news.unconfirmed === 1 ? "statement was" : "statements were"} found but could not be confirmed. `}
        Written by a model from SEC filings, and a detail can be wrong: check the quote. Not complete, and chosen for
        risk, so it leans to bad news. It does not affect the recommendation.
      </p>
    </div>
  )
}

function Line({ line }: { line: FilingNewsLine }) {
  const source = `${line.form}, ${formatDate(line.date)}`
  return (
    <li className="space-y-1.5 px-6 py-3 text-sm">
      <p className="break-words">{line.text}</p>
      <div className="text-xs text-muted">
        {line.url ? (
          <a
            href={line.url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`${source}: open the filing at the SEC in a new tab`}
            className="underline decoration-rule-2 underline-offset-4 hover:text-ink"
          >
            {source}
          </a>
        ) : (
          source
        )}
        {line.quotes.length > 0 && (
          <details className="mt-1.5">
            <summary className="cursor-pointer hover:text-ink">Quote from the filing</summary>
            {line.quotes.map((quote) => (
              <blockquote key={quote} className="mt-2 break-words border-l border-rule-2 pl-3 text-ink-2">
                {quote}
              </blockquote>
            ))}
          </details>
        )}
      </div>
    </li>
  )
}
