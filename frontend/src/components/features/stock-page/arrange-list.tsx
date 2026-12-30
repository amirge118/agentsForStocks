import { Button } from "@/components/ui/button"
import { he } from "@/lib/i18n/he"

import { neighbour, type Line } from "./arrange"

export type Act = "remove" | "up" | "down"

/** A question's listed blocks with their buttons. The page itself carries none. */
export function ArrangeList({
  question,
  lines,
  drawsNothing,
  onPress,
}: {
  question: string
  lines: Line[]
  drawsNothing: (line: Line) => boolean
  onPress: (line: Line, act: Act) => void
}) {
  if (lines.length === 0) return <p className="text-sm text-muted">{he.arrange.none}</p>
  return (
    <ul
      aria-label={he.arrange.list(question)}
      className="divide-y divide-rule rounded-card border border-rule bg-paper-2 px-3"
    >
      {lines.map((line) => {
        const { id, title } = line.block
        const button = (act: Act, disabled = false) => (
          <Button
            variant="outline"
            size="lg"
            data-act={act}
            disabled={disabled}
            // The visible words come first, so speaking them still reaches the button
            aria-label={`${he.arrange[act]}: ${title}`}
            onClick={() => onPress(line, act)}
          >
            {he.arrange[act]}
          </Button>
        )
        return (
          <li key={id} data-line={id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2">
            <span className="min-w-0 flex-1 basis-40 text-sm">
              {title}
              {drawsNothing(line) && <span className="block text-xs text-muted">{he.arrange.nothing}</span>}
            </span>
            <span className="flex flex-wrap gap-2">
              {button("remove")}
              {line.kind !== "placed" && (
                <>
                  {button("up", !neighbour(lines, id, -1))}
                  {button("down", !neighbour(lines, id, 1))}
                </>
              )}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
