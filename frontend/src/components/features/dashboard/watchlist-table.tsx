"use client"

import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  TouchSensor,
  useSensor,
  useSensors,
  type Announcements,
  type Modifier,
  type UniqueIdentifier,
} from "@dnd-kit/core"
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import Link from "next/link"
import { useEffect, useRef, useState, type ReactNode } from "react"

import { ActionBadge } from "@/components/features/stocks/action-badge"
import { CallMarker } from "@/components/features/stocks/call-explanation"
import { ComplianceMarker } from "@/components/features/stocks/compliance-marker"
import { Disclaimer } from "@/components/features/stocks/disclaimer"
import { ReviewMarker } from "@/components/features/stocks/review-marker"
import { English, Ltr, OriginalMark, Term } from "@/components/ui/bidi"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatConfidence, formatDate, formatScore, shownScore, toneClasses } from "@/lib/format"
import { useSymbols, useWatchlistMutations } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"

import { ScoreSparkline } from "./score-sparkline"

export function WatchlistTable() {
  const { data, isPending, isError, error, refetch } = useSymbols()
  const { reorder } = useWatchlistMutations()
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 150, tolerance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )

  if (isPending) {
    return (
      <div className="space-y-2 p-4" role="status" aria-label={he.watchlist.loading}>
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    )
  }

  if (isError) {
    return (
      <div role="alert" className="flex items-center justify-between p-6 text-sm">
        <span className="text-bad">
          {he.common.loadError(he.watchlist.what)}: <English>{error.message}</English>
        </span>
        <Button variant="outline" size="sm" onClick={() => void refetch()}>
          {he.common.retry}
        </Button>
      </div>
    )
  }

  if (data.length === 0) {
    return (
      <p role="status" className="p-6 text-sm text-muted">
        {he.watchlist.emptyStart}
        <Ltr>18:30</Ltr>
        {he.watchlist.emptyEnd}
      </p>
    )
  }

  const symbols = data.map((row) => row.symbol)
  // Every recommendation carries the same backend disclaimer; show it once under the table
  const disclaimer = data.find((row) => row.recommendation)?.recommendation?.disclaimer

  return (
    <>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        modifiers={[alongTheList]}
        accessibility={{
          announcements: announcements(symbols),
          screenReaderInstructions: { draggable: he.watchlist.dragHelp },
        }}
        onDragEnd={({ active, over }) => {
          if (!over || active.id === over.id) return
          reorder.mutate(arrayMove(symbols, symbols.indexOf(String(active.id)), symbols.indexOf(String(over.id))))
        }}
      >
        <Table aria-label={he.watchlist.title}>
          <TableHeader>
            <TableRow>
              <TableHead className="w-8">
                <span className="sr-only">{he.watchlist.dragColumn}</span>
              </TableHead>
              <TableHead>{he.common.symbol}</TableHead>
              <TableHead>{he.watchlist.recommendation}</TableHead>
              <TableHead className="text-end">{he.common.score}</TableHead>
              <TableHead className="hidden text-end sm:table-cell">
                <Term name="confidence" />
              </TableHead>
              <TableHead className="hidden sm:table-cell">{he.watchlist.date}</TableHead>
              <TableHead className="hidden lg:table-cell">{he.watchlist.trend}</TableHead>
              <TableHead className="hidden w-full md:table-cell">
                {he.watchlist.summary} <OriginalMark />
              </TableHead>
              <TableHead className="text-end">
                <span className="sr-only">{he.watchlist.controlsColumn}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <SortableContext items={symbols} strategy={verticalListSortingStrategy}>
              {data.map(({ symbol, recommendation: rec }, index) => (
                <SortableRow key={symbol} symbol={symbol}>
                  <TableCell className="font-mono font-medium">
                    <Link href={`/symbols/${symbol}`} className="hover:underline">
                      <Ltr>{symbol}</Ltr>
                    </Link>
                  </TableCell>
                  {rec ? (
                    <>
                      <TableCell>
                        <div className="flex flex-wrap items-center gap-2">
                          <ActionBadge action={rec.action} />
                          <ComplianceMarker status={rec.compliance.status} findings={rec.compliance.findings} />
                          <ReviewMarker reasons={rec.needs_review} />
                        </div>
                        <CallMarker
                          symbol={symbol}
                          explanation={rec.explanation}
                          reasoning={rec.reasoning}
                          heldByCap={rec.risk_override_applied && rec.action === "HOLD"}
                        />
                        {/* Their own columns are hidden on a phone */}
                        <div className="mt-1 whitespace-normal font-mono text-xs text-muted sm:hidden">
                          <Ltr>{formatConfidence(rec.confidence)}</Ltr> · <Ltr>{formatDate(rec.run_date)}</Ltr>
                        </div>
                      </TableCell>
                      <TableCell className="text-end font-mono">
                        <span className={cn("rounded-chip px-1.5 py-0.5", toneClasses(shownScore(rec.weighted_score ?? 0)))}>
                          {rec.weighted_score === null ? he.common.notAvailable : <Ltr>{formatScore(rec.weighted_score)}</Ltr>}
                        </span>
                      </TableCell>
                      <TableCell className="hidden text-end font-mono sm:table-cell">
                        <Ltr>{formatConfidence(rec.confidence)}</Ltr>
                      </TableCell>
                      <TableCell className="hidden text-muted sm:table-cell lg:whitespace-nowrap">
                        <Ltr>{formatDate(rec.run_date)}</Ltr>
                      </TableCell>
                      <TableCell className="hidden lg:table-cell">
                        <ScoreSparkline symbol={symbol} />
                      </TableCell>
                      <TableCell className="hidden max-w-0 text-muted md:table-cell">
                        {/* The block keeps the ellipsis on the English sentence's own end */}
                        <div lang="en" dir="ltr" className="truncate text-end">
                          {rec.reasoning}
                        </div>
                      </TableCell>
                    </>
                  ) : (
                    <>
                      {/* One cell per hidden column too, so the controls stay in their column at every width */}
                      <TableCell colSpan={2} className="text-muted">
                        {he.watchlist.notAnalysed}
                      </TableCell>
                      <TableCell className="hidden sm:table-cell" />
                      <TableCell className="hidden sm:table-cell" />
                      <TableCell className="hidden lg:table-cell" />
                      <TableCell className="hidden md:table-cell" />
                    </>
                  )}
                  <TableCell className="text-end">
                    <RowControls symbol={symbol} index={index} symbols={symbols} />
                  </TableCell>
                </SortableRow>
              ))}
            </SortableContext>
          </TableBody>
        </Table>
      </DndContext>
      {disclaimer && (
        <div className="border-t border-rule px-4 py-3 text-xs text-muted">
          <Disclaimer text={disclaimer} />
        </div>
      )}
    </>
  )
}

/** What a screen reader hears while a row is lifted with the keyboard (space, arrows, space). */
function announcements(symbols: string[]): Announcements {
  const at = (id: UniqueIdentifier | undefined) => he.watchlist.position(symbols.indexOf(String(id)) + 1, symbols.length)
  return {
    onDragStart: ({ active }) => he.watchlist.pickedUp(String(active.id), at(active.id)),
    onDragOver: ({ active, over }) => (over ? he.watchlist.over(String(active.id), at(over.id)) : undefined),
    onDragEnd: ({ active, over }) =>
      over ? he.watchlist.moved(String(active.id), at(over.id)) : he.watchlist.dropped(String(active.id)),
    onDragCancel: ({ active }) => he.watchlist.cancelled(String(active.id)),
  }
}

/** Rows only move up and down. */
const alongTheList: Modifier = ({ transform }) => ({ ...transform, x: 0 })

const REDUCED_MOTION = "(prefers-reduced-motion: reduce)"

/** A table row that moves with the drag; only its grip starts one, so links and buttons still work. */
function SortableRow({ symbol, children }: { symbol: string; children: ReactNode }) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: symbol, attributes: { roleDescription: he.watchlist.sortable } })
  const still = typeof window !== "undefined" && window.matchMedia?.(REDUCED_MOTION).matches
  return (
    <TableRow
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition: still ? undefined : transition }}
      className={cn(
        "relative",
        // On a phone the remove question covers the row: what is under it takes no focus either
        "max-sm:has-[[data-asking]]:[&>td:not(:last-child)]:invisible",
        isDragging && "z-10 bg-paper-3",
      )}
    >
      <TableCell className="w-8 px-2">
        <button
          ref={setActivatorNodeRef}
          type="button"
          aria-label={he.watchlist.reorder(symbol)}
          className="flex h-8 w-6 cursor-grab touch-none items-center justify-center rounded-chip text-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-focus active:cursor-grabbing"
          {...attributes}
          {...listeners}
        >
          <span aria-hidden>⠿</span>
        </button>
      </TableCell>
      {children}
    </TableRow>
  )
}

/**
 * Move a symbol up or down, or remove it (the second click confirms; its history stays).
 * From sm up the controls sit in the row; on a phone they fold into one menu.
 */
function RowControls({ symbol, index, symbols }: { symbol: string; index: number; symbols: string[] }) {
  const { remove, reorder } = useWatchlistMutations()
  const [confirming, setConfirming] = useState(false)
  const keep = useRef<HTMLButtonElement>(null)
  const removeButton = useRef<HTMLButtonElement>(null)
  const menuTrigger = useRef<HTMLButtonElement>(null)
  const cancelled = useRef(false)
  // The button that was pressed leaves the page, so hand focus on: to the safe choice, and back after it
  useEffect(() => {
    if (confirming) {
      // After the phone menu has closed and tried to focus its trigger, which is already gone
      const timer = setTimeout(() => keep.current?.focus())
      return () => clearTimeout(timer)
    }
    if (cancelled.current) {
      cancelled.current = false
      // One of the two is hidden at this width and ignores the call
      menuTrigger.current?.focus()
      removeButton.current?.focus()
    }
  }, [confirming])
  const move = (delta: -1 | 1) => reorder.mutate(arrayMove(symbols, index, index + delta))
  const busy = remove.isPending || reorder.isPending
  const first = index === 0
  const last = index === symbols.length - 1

  const cancel = () => {
    cancelled.current = true
    setConfirming(false)
  }

  if (confirming) {
    // On a phone the question covers its row: in the column it would push "keep" off the screen
    return (
      <div
        data-asking
        onKeyDown={(event) => {
          if (event.key === "Escape") cancel()
        }}
        className="flex items-center justify-end gap-1 max-sm:absolute max-sm:inset-0 max-sm:justify-center max-sm:bg-paper-2">
        <Button variant="destructive" size="sm" disabled={busy} onClick={() => remove.mutate(symbol)}>
          {he.watchlist.removeSymbol(symbol)}
        </Button>
        <Button ref={keep} variant="ghost" size="sm" onClick={cancel}>
          {he.watchlist.keep}
        </Button>
      </div>
    )
  }

  return (
    <>
      <div className="hidden items-center justify-end gap-1 sm:flex">
        <Button variant="ghost" size="sm" aria-label={he.watchlist.moveUp(symbol)} disabled={busy || first} onClick={() => move(-1)}>
          ↑
        </Button>
        <Button variant="ghost" size="sm" aria-label={he.watchlist.moveDown(symbol)} disabled={busy || last} onClick={() => move(1)}>
          ↓
        </Button>
        <Button
          ref={removeButton}
          variant="ghost"
          size="sm"
          aria-label={he.watchlist.removeSymbol(symbol)}
          disabled={busy}
          onClick={() => setConfirming(true)}
        >
          {he.watchlist.remove}
        </Button>
      </div>
      <div className="flex justify-end sm:hidden">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button ref={menuTrigger} variant="ghost" size="sm" aria-label={he.watchlist.actionsFor(symbol)} disabled={busy}>
              <span aria-hidden>⋯</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem disabled={first} onSelect={() => move(-1)}>
              {he.watchlist.up}
            </DropdownMenuItem>
            <DropdownMenuItem disabled={last} onSelect={() => move(1)}>
              {he.watchlist.down}
            </DropdownMenuItem>
            <DropdownMenuItem className="text-bad" onSelect={() => setConfirming(true)}>
              {he.watchlist.remove}…
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </>
  )
}
