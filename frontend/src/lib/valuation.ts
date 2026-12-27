/** Mirrors IMPLAUSIBLE_MARGIN_OF_SAFETY in backend/app/agents/valuation.py (a fraction: 1 = +100%). */
const IMPLAUSIBLE_MARGIN_OF_SAFETY = 1

export type ValuationFit = "no-value" | "unfit" | "weak-fit" | "fits"

/** How far a stored valuation can be shown; the first rule that matches wins. */
export function valuationFit(v: {
  avg_intrinsic_value: number
  margin_of_safety: number
  cash_flow_dcf_fits?: boolean
}): ValuationFit {
  if (v.avg_intrinsic_value <= 0) return "no-value"
  if (v.margin_of_safety > IMPLAUSIBLE_MARGIN_OF_SAFETY) return "unfit"
  // Results stored before the flag existed count as fitting
  return v.cash_flow_dcf_fits === false ? "weak-fit" : "fits"
}
