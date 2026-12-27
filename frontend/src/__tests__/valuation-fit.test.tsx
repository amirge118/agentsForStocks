import { screen } from "@testing-library/react"

import { AgentDetail } from "@/components/features/stocks/agent-panels/variants"
import { valuationFit } from "@/lib/valuation"
import { renderWithProviders } from "@/test/render"

const stored = (margin: number, fits?: boolean, intrinsic = 3.65e12) => ({
  signal: "neutral",
  confidence: 50,
  reasoning: "r",
  dcf: { bear: 2.6e12, base: 3.9e12, bull: 5.1e12 },
  ev_ebitda_value: null,
  avg_intrinsic_value: intrinsic,
  margin_of_safety: margin,
  market_cap: 3.26e12,
  growth_rate: 0.158,
  implied_growth: 0.135,
  ...(fits === undefined ? {} : { cash_flow_dcf_fits: fits }),
})

const NO_VALUE = "N/A: no intrinsic value could be calculated"
const UNFIT = "The valuation model doesn't fit this company, so it gives no signal"
const WEAK = "Weak fit: a cash-flow model suits lenders and insurers poorly"
const BARS = "DCF scenarios against the market cap"

const show = (result: unknown) => renderWithProviders(<AgentDetail agent="valuation" result={result} />)
const toned = (root: HTMLElement) => root.querySelectorAll(".text-ok, .text-bad, .bg-ok, .bg-bad")

describe("valuationFit", () => {
  it.each([
    [0, true, "fits"],
    [0.2, true, "fits"],
    [1, true, "fits"],
    [1.01, true, "unfit"],
    [31.53, true, "unfit"],
    [0, false, "weak-fit"],
    [0.2, false, "weak-fit"],
    [1, false, "weak-fit"],
    [1.01, false, "unfit"],
    [31.53, false, "unfit"],
    [0, undefined, "fits"],
    [0.2, undefined, "fits"],
    [1, undefined, "fits"],
    [1.01, undefined, "unfit"],
    [31.53, undefined, "unfit"],
  ])("margin %p with the fit flag %p is %s", (margin, fits, expected) => {
    expect(valuationFit({ avg_intrinsic_value: 1, margin_of_safety: margin, cash_flow_dcf_fits: fits })).toBe(expected)
  })

  it("has no margin to call implausible when it is unknown", () => {
    expect(valuationFit({ avg_intrinsic_value: 1, margin_of_safety: null })).toBe("fits")
  })

  it.each([0, -5])("an intrinsic value of %p wins over every other rule", (intrinsic) => {
    expect(valuationFit({ avg_intrinsic_value: intrinsic, margin_of_safety: 31.53, cash_flow_dcf_fits: false })).toBe(
      "no-value",
    )
  })
})

describe("Valuation panel", () => {
  it.each([
    [0, true, "+0.00%"],
    [0.2, true, "+20.00%"],
    [1, true, "+100.00%"],
    [1, undefined, "+100.00%"],
  ])("shows margin %p (fit flag %p) with its tone", (margin, fits, text) => {
    show(stored(margin, fits))
    expect(screen.getByText(text)).toHaveClass("text-ok")
    expect(screen.getByLabelText(BARS)).toBeVisible()
    expect(screen.queryByText(UNFIT)).not.toBeInTheDocument()
    expect(screen.queryByText(WEAK)).not.toBeInTheDocument()
  })

  it.each([0, 0.2, 1])("shows margin %p of a weak fit without gain/loss colours", (margin) => {
    const { container } = show(stored(margin, false))
    expect(screen.getByText(WEAK)).toBeVisible()
    expect(screen.getByText("Margin of safety")).toBeVisible()
    expect(screen.getByLabelText(BARS)).toBeVisible()
    expect(toned(container)).toHaveLength(0)
  })

  it.each([
    [1.01, true, "+101.00%"],
    [31.53, true, "+3153.00%"],
    [1.01, false, "+101.00%"],
    [31.53, false, "+3153.00%"],
    [1.01, undefined, "+101.00%"],
    [31.53, undefined, "+3153.00%"],
  ])("gives no signal for margin %p (fit flag %p) and keeps the figures closed", (margin, fits, text) => {
    const { container } = show(stored(margin, fits))
    expect(screen.getByText(UNFIT)).toBeVisible()
    const summary = screen.getByText("Show the raw figures")
    const details = summary.closest("details")!
    expect(details).not.toHaveAttribute("open")
    for (const hidden of [screen.getByText(text), screen.getByText("Intrinsic value"), screen.getByLabelText(BARS)]) {
      expect(details).toContainElement(hidden)
      expect(hidden).not.toBeVisible()
    }
    expect(toned(container)).toHaveLength(0)
  })

  // 0 is what results stored before the margin could be null hold
  it.each([null, 0])("shows a stored margin of %p without a market cap as N/A, untoned", (margin) => {
    const { container } = show({ ...stored(0), margin_of_safety: margin, market_cap: 0, implied_growth: null })
    expect(screen.getByText("Margin of safety").closest("div")).toHaveTextContent("N/A")
    expect(screen.queryByText("+0.00%")).not.toBeInTheDocument()
    expect(screen.getByText("Market").parentElement).toHaveTextContent("N/A")
    expect(toned(container)).toHaveLength(0)
  })

  it.each([0, -1e9])("shows no figures for an intrinsic value of %p", (intrinsic) => {
    show(stored(31.53, false, intrinsic))
    expect(screen.getByText(NO_VALUE)).toBeVisible()
    expect(screen.queryByText("Margin of safety")).not.toBeInTheDocument()
    expect(screen.queryByLabelText(BARS)).not.toBeInTheDocument()
    expect(screen.queryByText("Show the raw figures")).not.toBeInTheDocument()
  })
})
