import type { Metadata } from "next"
import { Atkinson_Hyperlegible_Mono, IBM_Plex_Sans_Hebrew } from "next/font/google"
import type { ReactNode } from "react"

import { MainNav } from "@/components/features/common/main-nav"
import { he } from "@/lib/i18n/he"

import "./globals.css"
import { Providers } from "./providers"

// Console theme: IBM Plex Sans Hebrew for what a person reads, Atkinson Hyperlegible Mono for what was measured
const plexHebrew = IBM_Plex_Sans_Hebrew({
  subsets: ["hebrew", "latin"],
  weight: ["400", "500", "600"],
  variable: "--font-plex-hebrew",
  display: "swap",
})
const atkinsonMono = Atkinson_Hyperlegible_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-atkinson-mono",
  display: "swap",
  // next/font has no fallback metrics for this face; the mono fallback is close enough
  adjustFontFallback: false,
})

export const metadata: Metadata = {
  title: "agentsForStocks",
  description: he.app.description,
}

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="he" dir="rtl" className={`dark ${plexHebrew.variable} ${atkinsonMono.variable}`}>
      <body>
        <Providers>
          <a
            href="#content"
            className="sr-only focus:not-sr-only focus:absolute focus:start-4 focus:top-2 focus:z-50 focus:rounded-control focus:bg-paper focus:px-3 focus:py-2"
          >
            {he.app.skip}
          </a>
          <header className="border-b border-rule bg-paper-3">
            <MainNav />
          </header>
          <main id="content" className="mx-auto max-w-6xl space-y-6 px-4 py-6">{children}</main>
        </Providers>
      </body>
    </html>
  )
}
