import type { Page } from "@playwright/test"

/** axe-core is in the tree through eslint-plugin-jsx-a11y; no dependency of its own. */
const AXE = require.resolve("axe-core/axe.min.js")

interface Violation {
  id: string
  impact: string | null
  nodes: { target: string[] }[]
}

/** The serious and critical axe violations, one readable line each. */
export async function violations(page: Page): Promise<string[]> {
  await page.addScriptTag({ path: AXE })
  const found = await page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: () => Promise<{ violations: unknown[] }> } }).axe
    return (await axe.run()).violations
  })
  return (found as Violation[])
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)
}

/** How far the page would scroll sideways. The app clips x on html and body, so lift that to measure. */
export async function sidewaysOverflow(page: Page): Promise<number> {
  await page.addStyleTag({ content: "html, body { overflow-x: visible !important; }" })
  return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
}
