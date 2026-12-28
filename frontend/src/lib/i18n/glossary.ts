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
  marketCap: { en: "market cap", he: "שווי שוק" },
  grossMargin: { en: "gross margin", he: "רווח גולמי ממוצע" },
  freeCashFlowGrowth: { en: "FCF CAGR", he: "תזרים חופשי, גידול שנתי" },
  revenueGrowth: { en: "revenue growth", he: "צמיחה בהכנסות" },
  beatRate: { en: "beats", he: "דוחות מעל התחזית" },
  impliedGrowth: { en: "implied growth", he: "צמיחה שהמחיר מניח" },
  sma20Gap: { en: "vs 20-day average", he: "מול ממוצע 20 יום" },
  nextReport: { en: "next report", he: "הדוח הבא" },
  distanceToLimit: { en: "distance to limit", he: "מרחק מהסף" },
  daysToReport: { en: "days to report", he: "ימים עד הדוח" },
} as const satisfies Record<string, GlossaryEntry>

export type Term = keyof typeof GLOSSARY

/** The term as plain text, for attributes and other places that take a string. */
export function termText({ he, en }: GlossaryEntry): string {
  return he ? `${he} (${en})` : en
}
