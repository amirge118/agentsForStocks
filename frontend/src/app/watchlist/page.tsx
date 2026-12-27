import { redirect } from "next/navigation"

/** The watchlist is the home page; old links and bookmarks still land on it. */
export default function WatchlistPage() {
  redirect("/")
}
