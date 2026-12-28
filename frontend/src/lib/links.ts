/**
 * A link from outside text, or null: only http and https open, and never one that carries a
 * user name (`https://bank.com@evil.example`). The host is read from the parsed address,
 * never from the provider's words.
 */
export function webLink(value: unknown): { href: string; host: string } | null {
  if (typeof value !== "string") return null
  try {
    const url = new URL(value)
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || !url.hostname) return null
    return { href: url.href, host: url.hostname }
  } catch {
    return null
  }
}
