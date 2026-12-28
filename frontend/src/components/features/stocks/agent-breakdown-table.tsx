import { ComplianceMarker } from "@/components/features/stocks/compliance-marker"
import { ReviewMarker } from "@/components/features/stocks/review-marker"
import { SignalText } from "@/components/features/stocks/signal-text"
import { Ltr, OriginalMark, Term } from "@/components/ui/bidi"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatConfidence, formatScore, toneClasses } from "@/lib/format"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import { cn } from "@/lib/utils"
import type { Contribution } from "@/types/api"

export function AgentBreakdownTable({ breakdown }: { breakdown: readonly Contribution[] }) {
  return (
    <Table aria-label={he.recommendation.breakdown}>
      <TableHeader>
        <TableRow>
          <TableHead>{he.common.analyst}</TableHead>
          <TableHead>{he.common.signal}</TableHead>
          <TableHead className="text-end">
            <Term name="confidence" />
          </TableHead>
          <TableHead className="text-end">{he.common.weight}</TableHead>
          <TableHead className="text-end">{he.recommendation.contribution}</TableHead>
          <TableHead className="hidden lg:table-cell">
            {he.recommendation.reasoning} <OriginalMark />
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {breakdown.map((c) => (
          <TableRow key={c.agent}>
            <TableCell className="font-medium">{he.names.agent(c.agent)}</TableCell>
            <TableCell>
              <div className="flex items-center gap-2">
                <SignalText signal={c.signal} />
                <ComplianceMarker status={c.compliance_status} findings={c.compliance_findings} />
                <ReviewMarker reasons={c.needs_review} />
              </div>
            </TableCell>
            <TableCell className="text-end font-mono">
              {c.signal === "missing" ? "—" : <Ltr>{formatConfidence(c.confidence)}</Ltr>}
            </TableCell>
            <TableCell className="text-end font-mono">{c.weight}</TableCell>
            <TableCell className="text-end font-mono">
              <span className={cn("rounded-chip px-1.5 py-0.5", toneClasses(c.contribution))}>
                <Ltr>{formatScore(c.contribution)}</Ltr>
              </span>
            </TableCell>
            <TableCell className="hidden max-w-sm text-muted lg:table-cell">
              <div lang="en" dir="ltr" className="truncate text-end">
                {clean(c.reasoning)}
              </div>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
