"use client"

/**
 * The saved layout of the regular stock page. A change shows at once; the saves run one
 * at a time and each sends the list as it then is, so quick presses lose nothing and
 * can't arrive out of order.
 */
import { useIsMutating, useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query"

import { useRepositories } from "@/lib/api/repository-context"
import { toast } from "@/lib/hooks/use-toast"
import { he } from "@/lib/i18n/he"
import type { Layout } from "@/types/api"

export const layoutKey = ["layouts", "stock"] as const
const SAVE = ["layouts", "stock", "save"] as const
const SCOPE = { id: "stock-layout" }

/** What the server last confirmed, while saves are under way: where a refusal returns to. */
const confirmed = new WeakMap<QueryClient, Layout>()

/** Inventory statuses say which blocks the page shows, for every symbol. */
const inventories = (client: QueryClient) =>
  client.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] === "symbols" && queryKey[2] === "inventory" })

export function useStockLayout() {
  const { layouts } = useRepositories()
  const client = useQueryClient()
  return useQuery({
    queryKey: layoutKey,
    queryFn: async () => {
      const read = await layouts.get()
      // While saves are under way the server is behind: a read must not undo what was pressed
      return confirmed.has(client) ? (client.getQueryData<Layout>(layoutKey) ?? read) : read
    },
  })
}

export function useLayoutChanges() {
  const { layouts } = useRepositories()
  const client = useQueryClient()
  const read = () => client.getQueryData<Layout>(layoutKey)

  const save = useMutation({
    mutationKey: SAVE,
    scope: SCOPE,
    onMutate: async (change: (blocks: string[]) => string[]) => {
      await client.cancelQueries({ queryKey: layoutKey })
      const current = read()
      // Nothing is ever saved over a layout that wasn't read
      if (!current) return
      if (!confirmed.has(client)) confirmed.set(client, current)
      client.setQueryData<Layout>(layoutKey, { blocks: change(current.blocks), is_default: false })
    },
    mutationFn: async () => {
      const wanted = read()
      const saved = confirmed.get(client)
      // An earlier save carried this list already, or a refusal took the change back
      if (!wanted || !saved || wanted.blocks.join() === saved.blocks.join()) return
      confirmed.set(client, await layouts.save(wanted.blocks))
    },
    onError: () => {
      const saved = confirmed.get(client)
      if (saved) client.setQueryData(layoutKey, saved)
      toast({ variant: "destructive", title: he.arrange.saveFailed, description: he.arrange.saveFailedDetail })
    },
    onSettled: async () => {
      // More presses are waiting: the last of them refreshes
      if (client.isMutating({ mutationKey: SAVE }) > 1) return
      confirmed.delete(client)
      await Promise.all([client.invalidateQueries({ queryKey: layoutKey }), inventories(client)])
    },
  })

  /** Waits for the saves before it. */
  const reset = useMutation({
    scope: SCOPE,
    mutationFn: async () => {
      await client.cancelQueries({ queryKey: layoutKey })
      await layouts.reset()
      try {
        client.setQueryData(layoutKey, await layouts.get())
      } catch {
        // The old list is gone and the new one unread: unknown, so nothing can be saved over it
        await client.resetQueries({ queryKey: layoutKey })
      }
    },
    onSuccess: () => inventories(client),
  })

  return { change: save.mutate, reset, saving: useIsMutating({ mutationKey: SAVE }) > 0 }
}
