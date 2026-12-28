import { render, screen } from "@testing-library/react"
import { readdirSync, readFileSync } from "node:fs"
import path from "node:path"

import { Disclaimer } from "@/components/features/stocks/disclaimer"
import { Ltr, Original, Term } from "@/components/ui/bidi"
import { Table } from "@/components/ui/table"
import { GLOSSARY, termText } from "@/lib/i18n/glossary"
import { DATA_GAPS, he, lookup } from "@/lib/i18n/he"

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

/** The field names of the agents' `*Data` dataclasses: what the backend sends as data_gaps. */
function backendInputs(): string[] {
  const agents = path.join(__dirname, "../../../backend/app/agents")
  const sources = readdirSync(agents)
    .filter((file) => file.endsWith(".py"))
    .map((file) => readFileSync(path.join(agents, file), "utf8"))
  const classes = sources.flatMap((source) => [...source.matchAll(/^class \w+Data:\n((?:(?: {4}.*)?\n)+)/gm)])
  // Guards the pattern itself: a change of style must not leave nothing to compare
  expect(classes.length).toBeGreaterThanOrEqual(11)
  return classes.flatMap(([, body]) => [...body!.matchAll(/^ {4}(\w+):/gm)].map(([, field]) => field!))
}

describe("the names of an agent's inputs", () => {
  it("has Hebrew for exactly the inputs the backend can send", () => {
    // "data" stands for an input that is not a dataclass (backend/app/agents/contracts.py)
    expect(Object.keys(DATA_GAPS).sort()).toEqual([...new Set([...backendInputs(), "data"])].sort())
  })

  it("shows one name once when two inputs share it", () => {
    expect(he.names.dataGaps(["income", "balance", "fmp_income"])).toBe("דוח רווח והפסד, מאזן")
  })
})

describe("a table that scrolls sideways", () => {
  const observer = global.ResizeObserver

  afterEach(() => {
    global.ResizeObserver = observer
    jest.restoreAllMocks()
  })

  it.each([
    [500, true],
    [300, false],
  ])("with content %ipx wide in a 300px box, is a named region: %s", (content, scrolls) => {
    jest.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(content)
    jest.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(300)
    global.ResizeObserver = class {
      constructor(private readonly callback: ResizeObserverCallback) {}
      observe() {
        this.callback([], this)
      }
      unobserve() {}
      disconnect() {}
    }
    render(<Table aria-label="הרצות" />)
    expect(screen.queryByRole("region", { name: "הרצות" }) !== null).toBe(scrolls)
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
