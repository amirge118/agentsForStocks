import { Badge } from "@/components/ui/badge"
import { English } from "@/components/ui/bidi"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { he } from "@/lib/i18n/he"
import { clean } from "@/lib/text"
import type { ComplianceFinding, ComplianceStatus } from "@/types/api"

/** The rule in Hebrew, plus the phrase it caught (the model's own English) when there is one. */
export function FindingLabel({ finding }: { finding: ComplianceFinding }) {
  return (
    <>
      {clean(he.names.complianceRule(finding.rule))}
      {finding.phrase && (
        <>
          {" "}
          <English className="font-mono">“{finding.phrase}”</English>
        </>
      )}
    </>
  )
}

/**
 * Short marker for text the compliance review flagged or replaced, with the
 * findings in a tooltip (on hover and keyboard focus).
 * Renders nothing when the review passed or its outcome is unknown.
 */
export function ComplianceMarker({
  status,
  findings = [],
}: {
  status: ComplianceStatus | null | undefined
  findings?: readonly ComplianceFinding[]
}) {
  if (status !== "flag" && status !== "fail") return null

  const badge = (
    <Badge
      variant={status === "fail" ? "loss" : "outline"}
      // A label on a plain element is not read; "note" lets it be
      role="note"
      aria-label={status === "fail" ? he.compliance.replacedLong : he.compliance.flaggedLong}
      tabIndex={findings.length > 0 ? 0 : undefined}
      className={findings.length > 0 ? "cursor-help" : undefined}
    >
      {status === "fail" ? he.compliance.replaced : he.compliance.flagged}
    </Badge>
  )
  if (findings.length === 0) return badge

  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>{badge}</TooltipTrigger>
        <TooltipContent>
          <ul className="space-y-0.5">
            {findings.map((f, i) => (
              <li key={`${f.rule}-${i}`}>
                <FindingLabel finding={f} />
              </li>
            ))}
          </ul>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  )
}
