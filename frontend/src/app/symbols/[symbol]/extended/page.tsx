import { ExtendedPage } from "@/components/features/extended/extended-page"

export default async function ExtendedSymbolPage({ params }: { params: Promise<{ symbol: string }> }) {
  const symbol = decodeURIComponent((await params).symbol).toUpperCase()
  return <ExtendedPage symbol={symbol} />
}
