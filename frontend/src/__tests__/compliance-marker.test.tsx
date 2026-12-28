import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { ComplianceMarker, FindingLabel } from "@/components/features/stocks/compliance-marker"

const promissory = { rule: "promissory_language", severity: "fail" as const, phrase: "guaranteed" }
const noRisk = { rule: "missing_risk_discussion", severity: "flag" as const, phrase: "" }

describe("ComplianceMarker", () => {
  it("renders nothing when the review passed or is unknown", () => {
    const { container, rerender } = render(<ComplianceMarker status="pass" findings={[promissory]} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<ComplianceMarker status={null} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("shows the findings in a tooltip on keyboard focus", async () => {
    render(<ComplianceMarker status="fail" findings={[promissory, noRisk]} />)

    await userEvent.tab()
    const badge = screen.getByLabelText("בדיקת ניסוח: הנימוק המקורי הוחלף")
    expect(badge).toHaveFocus()

    const tooltip = await screen.findByRole("tooltip")
    expect(tooltip).toHaveTextContent("ניסוח שמבטיח תוצאה “guaranteed”")
    expect(tooltip).toHaveTextContent("לא צוינו סיכונים")
  })

  it("has no tooltip and is not focusable without findings", async () => {
    render(<ComplianceMarker status="flag" />)

    await userEvent.tab()
    expect(screen.getByLabelText("בדיקת ניסוח: סומן")).not.toHaveFocus()
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument()
  })

  it("shows a rule without a Hebrew name in English, not as a key", () => {
    const { container } = render(<FindingLabel finding={{ rule: "new_rule", severity: "flag", phrase: "" }} />)
    expect(container).toHaveTextContent("new rule")
  })
})
