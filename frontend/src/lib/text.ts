/**
 * Outside text without direction controls or other format characters: they could reorder the
 * page's own words around it.
 */
export function clean(text: string): string {
  return text.replace(/\p{Cf}/gu, "")
}
