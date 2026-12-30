/**
 * What the regular page draws for a saved layout (docs/DESIGN.md 3.1.1). Pure: the layout
 * lists block ids in order, the inventory says what each block is. /explanations is never
 * filtered by the server.
 */
import type { InventoryBlock, Question, Sentence } from "@/types/api"

export interface Drawn {
  /** The question's sentences, in the order they are drawn */
  sentences: Sentence[]
  /** Whether a sentence (and so its figure) is still on the page */
  has: (sentenceId: string) => boolean
  description: boolean
  lesson: boolean
  /** Whether an agent's row is drawn under "who said it" */
  view: (agent: string) => boolean
  /** The added cards of this question, in layout order */
  cards: InventoryBlock[]
}

/** The page as it is without any arranging. */
export function asIs(question: Question): Drawn {
  return {
    sentences: question.sentences,
    has: () => true,
    description: true,
    lesson: true,
    view: () => true,
    cards: [],
  }
}

export function arrange(question: Question, layout: readonly string[], blocks: InventoryBlock[]): Drawn {
  const at = new Map(layout.map((id, i) => [id, i]))
  const byId = new Map(blocks.map((b) => [b.id, b]))
  const owners = new Map(blocks.flatMap((b) => b.sentences.map((s) => [s, b] as const)))
  /** Only a native block can be taken off; what no block owns, and fixed blocks, stay */
  const stays = (id: string) => {
    const block = byId.get(id)
    return block?.drawing !== "native" || at.has(id)
  }
  const has = (sentenceId: string) => {
    const owner = owners.get(sentenceId)
    return !owner || stays(owner.id)
  }

  // Listed sentences go in list order; any other stays behind the one it follows in the API
  const lead: Sentence[] = []
  const runs: { position: number; sentences: Sentence[] }[] = []
  for (const sentence of question.sentences) {
    if (!has(sentence.id)) continue
    const owner = owners.get(sentence.id)
    const position = owner?.drawing === "native" && owner.question === question.id ? at.get(owner.id) : undefined
    if (position !== undefined) runs.push({ position, sentences: [sentence] })
    else (runs.at(-1)?.sentences ?? lead).push(sentence)
  }
  runs.sort((a, b) => a.position - b.position)

  return {
    sentences: [...lead, ...runs.flatMap((r) => r.sentences)],
    has,
    description: stays("broad_analysis.description"),
    lesson: stays("outcome_review.lessons"),
    view: (agent) => stays(`${agent}.view`),
    cards: layout.flatMap((id) => {
      const block = byId.get(id)
      return block?.drawing === "card" && block.question === question.id ? [block] : []
    }),
  }
}

/** A block with a line in the arranging list; only sentence blocks and cards move. */
export interface Line {
  block: InventoryBlock
  kind: "sentence" | "card" | "placed"
}

/** A question's listed blocks, in layout order. */
export function lines(question: Question["id"], layout: readonly string[], blocks: InventoryBlock[]): Line[] {
  const byId = new Map(blocks.map((b) => [b.id, b]))
  return layout.flatMap((id): Line[] => {
    const block = byId.get(id)
    if (!block || block.question !== question) return []
    if (block.drawing === "card") return [{ block, kind: "card" }]
    if (block.drawing !== "native") return []
    return [{ block, kind: block.sentences.length > 0 ? "sentence" : "placed" }]
  })
}

/** The line a move swaps with: the nearest of the same kind in the question. */
export function neighbour(list: Line[], id: string, step: -1 | 1): string | undefined {
  const line = list.find((l) => l.block.id === id)
  const peers = list.filter((l) => l.kind === line?.kind && l.kind !== "placed")
  return peers[peers.findIndex((l) => l.block.id === id) + step]?.block.id
}

export function swap(layout: readonly string[], a: string, b: string): string[] {
  return layout.map((id) => (id === a ? b : id === b ? a : id))
}
