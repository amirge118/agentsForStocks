import { StockPage } from "@/components/features/stock-page/stock-page"

export default async function SymbolPage({ params }: { params: Promise<{ symbol: string }> }) {
  const symbol = decodeURIComponent((await params).symbol).toUpperCase()
  return <StockPage symbol={symbol} />
}
