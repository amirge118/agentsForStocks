"use client"

/**
 * A native modal dialog: the browser traps focus and Escape closes it. Focus starts on
 * cancel and returns to what opened it (docs/DESIGN.md section 8). Mount it to open it.
 */
import { useId, useLayoutEffect, useRef } from "react"

import { Button } from "@/components/ui/button"

interface Props {
  title: string
  body: string
  confirm: string
  cancel: string
  /** The action is running: both buttons hold, and Escape does nothing */
  busy?: boolean
  /** Why the last try failed */
  failed?: string
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({ title, body, confirm, cancel, busy = false, failed, onConfirm, onCancel }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const first = useRef<HTMLButtonElement>(null)
  const heading = useId()
  const text = useId()

  useLayoutEffect(() => {
    const element = dialog.current!
    const opener = document.activeElement
    // jsdom has no showModal: the dialog still opens there, without the modal behaviour
    if (element.showModal) element.showModal()
    else element.setAttribute("open", "")
    first.current?.focus()
    return () => {
      element.close?.()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])

  // Disabled buttons drop focus to the body. Keys would then miss the dialog, and Chromium
  // closes it on a second Escape whatever `cancel` said: keep focus on the dialog itself
  useLayoutEffect(() => {
    if (busy) dialog.current?.focus()
  }, [busy])

  useLayoutEffect(() => {
    if (failed) first.current?.focus()
  }, [failed])

  return (
    <dialog
      ref={dialog}
      tabIndex={-1}
      aria-labelledby={heading}
      aria-describedby={text}
      // Escape: the owner unmounts the dialog, so the browser doesn't close it on its own
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onCancel()
      }}
      onKeyDown={(event) => {
        if (event.key !== "Escape") return
        event.preventDefault()
        if (!busy) onCancel()
      }}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] space-y-4 rounded-card border border-rule-2 bg-paper-2 p-5 text-ink backdrop:bg-paper-3/80"
    >
      <h2 id={heading} className="text-xl">
        {title}
      </h2>
      <p id={text} className="text-ink-2">
        {body}
      </p>
      {failed && (
        <p role="alert" className="text-sm text-bad">
          {failed}
        </p>
      )}
      <div className="flex flex-wrap gap-3">
        <Button ref={first} variant="outline" size="lg" disabled={busy} onClick={onCancel}>
          {cancel}
        </Button>
        <Button variant="destructive" size="lg" aria-busy={busy} disabled={busy} onClick={onConfirm}>
          {confirm}
        </Button>
      </div>
    </dialog>
  )
}
