/** Mirrors IMPLAUSIBLE_MARGIN_OF_SAFETY in backend/app/agents/valuation.py (a fraction: 1 = +100%). */
const IMPLAUSIBLE_MARGIN_OF_SAFETY = 1

export type ValuationFit = "no-value" | "unfit" | "weak-fit" | "fits"

/** null without a market cap: results stored before the margin could be null hold 0 there. */
export function marginOfSafety(v: { margin_of_safety: number | null; market_cap: number }): number | null {
  return v.market_cap > 0 ? v.margin_of_safety : null
}

/** How far a stored valuation can be shown; the first rule that matches wins. */
export function valuationFit(v: {
  avg_intrinsic_value: number
  margin_of_safety: number | null
  cash_flow_dcf_fits?: boolean
}): ValuationFit {
  if (v.avg_intrinsic_value <= 0) return "no-value"
  if (v.margin_of_safety !== null && v.margin_of_safety > IMPLAUSIBLE_MARGIN_OF_SAFETY) return "unfit"
  // Results stored before the flag existed count as fitting
  return v.cash_flow_dcf_fits === false ? "weak-fit" : "fits"
}
