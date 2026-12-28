/**
 * The extended page's states, from the backend's own contract file: inventory-contract.json
 * holds invented results and the status the backend gives each block for them.
 */
import { AgentResultSchema, InventorySchema, type AgentResult, type Inventory, type InventoryBlock } from "@/types/api"

import contract from "./inventory-contract.json"

export type ExtendedState = keyof typeof contract
export const STATES = Object.keys(contract) as ExtendedState[]

export function inventoryFixture(state: ExtendedState): { inventory: Inventory; results: AgentResult[] } {
  return {
    inventory: InventorySchema.parse(contract[state].inventory),
    results: contract[state].results.map((row) => AgentResultSchema.parse(row)),
  }
}

export const REASONS: [reason: NonNullable<InventoryBlock["reason"]>, text: string][] = [
  ["provider_returned_nothing", "ספק הנתונים לא החזיר אותו"],
  ["not_in_plan", "תוכנית הנתונים הנוכחית לא כוללת אותו"],
  ["not_relevant", "לא רלוונטי לסוג ההשקעה הזה"],
  ["not_run", "הסוכן עוד לא שמר תוצאה למניה הזאת"],
  ["not_run_since_added", "הסוכן עוד לא רץ מאז שהתחלנו לשמור את הנתון"],
  ["unknown", "חסר, הסיבה לא ידועה"],
]

/** One block of each reason, over a full company: the "missing data" state. */
export function withMissing(inventory: Inventory, ids: string[]): Inventory {
  return {
    ...inventory,
    blocks: inventory.blocks.map((block) => {
      const at = ids.indexOf(block.id)
      if (at < 0) return block
      const [reason, reason_text] = REASONS[at % REASONS.length]!
      return { ...block, status: "missing", reason, reason_text, data_date: null }
    }),
  }
}
