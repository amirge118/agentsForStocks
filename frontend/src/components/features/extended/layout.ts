import type { InventoryBlock } from "@/types/api"

import { isWide } from "./block-card"

/**
 * The cards that take a whole row of the two-column grid: the wide ones, and any card that
 * would sit alone on its row. The order never changes, so reading and focus follow the eye.
 */
export function fullRows(blocks: InventoryBlock[]): Set<string> {
  const full = new Set<string>()
  let waiting: InventoryBlock | null = null // the card at the start of an unfinished row
  for (const block of blocks) {
    if (isWide(block)) {
      if (waiting) full.add(waiting.id)
      full.add(block.id)
      waiting = null
    } else {
      waiting = waiting ? null : block
    }
  }
  if (waiting) full.add(waiting.id)
  return full
}
