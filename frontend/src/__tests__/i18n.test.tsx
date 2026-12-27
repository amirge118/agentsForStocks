import { render, screen } from "@testing-library/react"

import { Disclaimer } from "@/components/features/stocks/disclaimer"
import { Ltr, Original, Term } from "@/components/ui/bidi"
import { GLOSSARY, termText } from "@/lib/i18n/glossary"
import { he, lookup } from "@/lib/i18n/he"

describe("a text with no Hebrew version", () => {
  it("shows the English value, never an empty label or a key", () => {
    expect(he.names.agent("new_agent")).toBe("new agent")
    expect(he.names.dataGap("price_history")).toBe("price history")
    expect(he.names.signal("mixed")).toBe("mixed")
    expect(lookup({ empty: "" }, "empty")).toBe("empty")
    // Not a lookup into the object's own prototype
    expect(lookup({}, "constructor")).toBe("constructor")
  })

  it("shows a glossary term in English alone", () => {
    expect(termText({ en: "moat" })).toBe("moat")
  })

  it("shows another disclaimer as it came, marked as English", () => {
    render(<Disclaimer text="A new wording." />)
    expect(screen.getByText("A new wording.")).toHaveAttribute("lang", "en")
    expect(screen.getByText("מקור באנגלית")).toBeInTheDocument()
  })
})

describe("the glossary", () => {
  it.each(Object.entries(GLOSSARY))("%s has Hebrew with the English beside it", (name, entry) => {
    const { container } = render(<Term name={name as keyof typeof GLOSSARY} />)
    expect(container).toHaveTextContent(`${entry.he} (${entry.en})`)
    expect(screen.getByText(entry.en)).toHaveAttribute("dir", "ltr")
  })
})

describe("direction", () => {
  it("isolates figures and marks original English with who wrote it", () => {
    render(
      <>
        <Ltr>-6.0</Ltr>
        <Original by="model">Wide moat.</Original>
      </>,
    )
    expect(screen.getByText("-6.0")).toHaveAttribute("dir", "ltr")
    expect(screen.getByText("Wide moat.")).toHaveAttribute("lang", "en")
    expect(screen.getByText("Wide moat.")).toHaveAttribute("dir", "ltr")
    expect(screen.getByText("מקור באנגלית, מאת המודל")).toBeInTheDocument()
  })
})
