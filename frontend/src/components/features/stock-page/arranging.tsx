"use client"

/** "Arrange the page": what is on, what is pressed, and where focus goes (docs/DESIGN.md 3.1.1). */
import { useLayoutEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { ConfirmDialog } from "@/components/ui/confirm-dialog"
import { useLayoutChanges } from "@/lib/hooks/layout"
import { he } from "@/lib/i18n/he"
import type { InventoryBlock, Layout, Question } from "@/types/api"

import { lines, neighbour, swap, type Line } from "./arrange"
import type { Act } from "./arrange-list"

interface Pressed {
  id: string
  act: Act
  question: Question["id"]
  /** The lines that take over when this one goes: the next, else the previous */
  after: (string | undefined)[]
  /** Not yet followed by focus: the list hasn't changed since the press */
  fresh: boolean
  /** The list as focus last saw it */
  seen: string | undefined
}

export function useArranging(layout: Layout | undefined, blocks: InventoryBlock[]) {
  const [on, setOn] = useState(false)
  const [asking, setAsking] = useState(false)
  const [said, setSaid] = useState("")
  const { change, reset, saving } = useLayoutChanges(() => setSaid(he.arrange.notSaved))
  const root = useRef<HTMLDivElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const pressed = useRef<Pressed | null>(null)
  const afterReset = useRef(false)
  const order = layout?.blocks.join()

  // Moving a line in the DOM, or removing it, drops focus: put it where the reader expects it
  useLayoutEffect(() => {
    const press = pressed.current
    const at = root.current
    if (!press || !at || !on) return
    const changed = press.seen !== order
    press.seen = order
    const active = document.activeElement
    const lost = active === document.body || (active instanceof HTMLButtonElement && active.disabled)
    // A press is over once the list has followed it and the save has settled
    const over = () => {
      if (!press.fresh && !saving) pressed.current = null
    }
    if (!changed || (!press.fresh && !lost)) return over()
    press.fresh = false
    const button = (id: string | undefined, act: Act) =>
      at.querySelector<HTMLButtonElement>(`[data-line="${id}"] [data-act="${act}"]:not(:disabled)`)
    const opposite = press.act === "up" ? "down" : "up"
    const target =
      button(press.id, press.act) ??
      (press.act === "remove" ? null : (button(press.id, opposite) ?? button(press.id, "remove"))) ??
      press.after.map((id) => button(id, "remove")).find(Boolean) ??
      at.querySelector<HTMLElement>(`#question-${press.question}`)
    target?.focus()
    over()
  }, [order, on, saving])

  useLayoutEffect(() => {
    if (asking || !afterReset.current) return
    afterReset.current = false
    // No button after a reset that couldn't be read back: the message says why
    ;(toggle.current ?? root.current?.querySelector<HTMLElement>("[data-layout-unknown]"))?.focus()
  }, [asking])

  const press = (question: Question["id"], line: Line, act: Act) => {
    const { id, title } = line.block
    const ids = lines(question, layout?.blocks ?? [], blocks).map((l) => l.block.id)
    const at = ids.indexOf(id)
    pressed.current = { id, act, question, after: [ids[at + 1], ids[at - 1]], fresh: true, seen: order }
    // Worked out on the list as it is when applied, so a second quick press builds on the first
    change((current) => {
      if (act === "remove") {
        setSaid(he.arrange.removed(title))
        return current.filter((other) => other !== id)
      }
      const list = lines(question, current, blocks)
      const other = neighbour(list, id, act === "up" ? -1 : 1)
      if (!other) return current
      const next = swap(current, id, other)
      const peers = lines(question, next, blocks).filter((l) => l.kind === line.kind)
      const place = peers.findIndex((l) => l.block.id === id) + 1
      setSaid(he.arrange[act === "up" ? "movedUp" : "movedDown"](title, place, peers.length))
      return next
    })
  }

  const close = () => {
    reset.reset()
    setAsking(false)
  }

  return {
    on,
    root,
    press,
    buttons: (
      <>
        <Button
          ref={toggle}
          variant="outline"
          size="lg"
          aria-pressed={on}
          className="aria-pressed:border-accent aria-pressed:bg-accent-soft aria-pressed:font-semibold"
          onClick={() => {
            pressed.current = null
            setOn(!on)
          }}
        >
          {he.arrange.toggle}
        </Button>
        {on && layout && !layout.is_default && (
          <Button variant="outline" size="lg" onClick={() => setAsking(true)}>
            {he.arrange.reset}
          </Button>
        )}
      </>
    ),
    extras: (
      <>
        <p role="status" className="sr-only">
          {said}
        </p>
        {asking && (
          <ConfirmDialog
            title={he.arrange.resetTitle}
            body={he.arrange.resetBody}
            confirm={he.arrange.resetConfirm}
            cancel={he.arrange.cancel}
            busy={reset.isPending}
            failed={reset.isError ? he.arrange.resetFailed : undefined}
            onCancel={close}
            onConfirm={() => {
              pressed.current = null
              reset.mutate(undefined, {
                onSuccess: () => {
                  setSaid(he.arrange.wasReset)
                  afterReset.current = true
                  close()
                },
              })
            }}
          />
        )}
      </>
    ),
  }
}
