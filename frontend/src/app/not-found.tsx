import Link from "next/link"

import { he } from "@/lib/i18n/he"

export default function NotFound() {
  return (
    <div className="space-y-3">
      <h1 className="text-xl">{he.app.notFound}</h1>
      <Link href="/" className="underline decoration-control underline-offset-4 hover:text-accent">
        {he.app.home}
      </Link>
    </div>
  )
}
