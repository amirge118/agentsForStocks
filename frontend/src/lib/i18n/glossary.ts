/**
 * The professional terms, in one place: Hebrew first, the English term beside it.
 * A term without a Hebrew entry shows its English one.
 */
export interface GlossaryEntry {
  readonly en: string
  readonly he?: string
}

export const GLOSSARY = {
  marginOfSafety: { en: "margin of safety", he: "מרווח ביטחון" },
  moat: { en: "moat", he: "יתרון תחרותי (חפיר)" },
  freeCashFlow: { en: "free cash flow", he: "תזרים מזומנים חופשי" },
  beta: { en: "beta", he: "ביטא" },
  currentRatio: { en: "current ratio", he: "יחס שוטף" },
  debtToEquity: { en: "debt/equity", he: "חוב להון" },
  alpha: { en: "alpha", he: "אלפא" },
  benchmark: { en: "benchmark", he: "מדד ייחוס" },
  confidence: { en: "confidence", he: "ביטחון" },
  cagr: { en: "CAGR", he: "צמיחה שנתית ממוצעת" },
} as const satisfies Record<string, GlossaryEntry>

export type Term = keyof typeof GLOSSARY

/** The term as plain text, for attributes and other places that take a string. */
export function termText({ he, en }: GlossaryEntry): string {
  return he ? `${he} (${en})` : en
}
