import { he } from "@/lib/i18n/he"
import { Badge } from "@/components/ui/badge"
import type { Compliance } from "@/types/api"

import { FindingLabel } from "./compliance-marker"
import { Disclaimer } from "./disclaimer"

/** Compliance review status + findings, and the disclaimer every recommendation carries. */
export function ComplianceNotice({
  compliance,
  disclaimer,
}: {
  compliance: Compliance
  disclaimer: string
}) {
  return (
    <div className="space-y-2 border-t border-rule pt-4 text-xs text-muted">
      {compliance.status !== "pass" && (
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label={he.compliance.review}>
          <Badge variant={compliance.status === "fail" ? "loss" : "outline"}>
            {compliance.status === "fail" ? he.compliance.replacedLong : he.compliance.flaggedLong}
          </Badge>
          {compliance.findings.map((f, i) => (
            <span key={`${f.rule}-${i}`}>
              <FindingLabel finding={f} />
            </span>
          ))}
        </div>
      )}
      <Disclaimer text={disclaimer} />
    </div>
  )
}
