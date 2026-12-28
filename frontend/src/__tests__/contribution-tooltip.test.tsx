import { render } from "@testing-library/react"
import type { CSSProperties } from "react"

import { ContributionWaterfall } from "@/components/features/stocks/contribution-waterfall"

const tooltip = jest.fn()

// jsdom has no layout, so recharts draws nothing to hover: what the chart hands the tooltip is read instead
jest.mock("recharts", () => {
  const Pass = ({ children }: { children?: React.ReactNode }) => <>{children}</>
  const Nothing = () => null
  return {
    ResponsiveContainer: Pass,
    BarChart: Pass,
    Bar: Pass,
    Cell: Nothing,
    LabelList: Nothing,
    ReferenceLine: Nothing,
    XAxis: Nothing,
    YAxis: Nothing,
    Tooltip: (props: unknown) => {
      tooltip(props)
      return null
    },
  }
})

it("writes the tooltip's value in the page's ink, not in the series colour", () => {
  render(
    <ContributionWaterfall
      breakdown={[{ agent: "moat", signal: "bullish", confidence: 70, weight: 15, contribution: 10.5, reasoning: "r", needs_review: false }]}
      score={10.5}
    />,
  )
  const props = tooltip.mock.calls.at(-1)![0] as { itemStyle?: CSSProperties; labelStyle: CSSProperties }
  expect(props.itemStyle?.color).toBeTruthy()
  expect(props.itemStyle?.color).toBe(props.labelStyle.color)
})
