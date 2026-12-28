"use client"

import Link from "next/link"

import { Button } from "@/components/ui/button"
import { he } from "@/lib/i18n/he"

/** A page that crashed while rendering. The error's own text is internal and English: not shown. */
export default function ErrorPage({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <div role="alert" className="space-y-3">
      <h1 className="text-xl">{he.app.crashed}</h1>
      <p className="text-ink-2">{he.app.crashedHelp}</p>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" onClick={() => retry()}>
          {he.common.retry}
        </Button>
        <Link href="/" className="underline decoration-control underline-offset-4 hover:text-accent">
          {he.app.home}
        </Link>
      </div>
    </div>
  )
}
