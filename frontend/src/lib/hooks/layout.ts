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
/** The page waits for the layout before it draws; past this it is unknown */
const READ_LIMIT_MS = 5_000

class ReadTimeout extends Error {}

function bounded<T>(read: Promise<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new ReadTimeout("The layout read timed out")), READ_LIMIT_MS)
    void read.then(resolve, reject).finally(() => clearTimeout(timer))
  })
}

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
      const read = await bounded(layouts.get())
      // While saves are under way the server is behind: a read must not undo what was pressed
      return confirmed.has(client) ? (client.getQueryData<Layout>(layoutKey) ?? read) : read
    },
    // A read that hung once isn't waited for twice
    retry: (failures, error) => !(error instanceof ReadTimeout) && failures < 1,
  })
}

/** `onRefused`: a save was refused and the page is back at what was last confirmed. */
export function useLayoutChanges(onRefused: () => void) {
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
      onRefused()
      toast({ variant: "destructive", title: he.arrange.saveFailed, description: he.arrange.saveFailedDetail })
    },
    // The reads aren't awaited: the next press would wait for them, unsent
    onSettled: () => {
      // More presses are waiting: the last of them refreshes
      if (client.isMutating({ mutationKey: SAVE }) > 1) return
      confirmed.delete(client)
      void client.invalidateQueries({ queryKey: layoutKey })
      void inventories(client)
    },
  })

  /** Waits for the saves before it. */
  const reset = useMutation({
    scope: SCOPE,
    mutationFn: async () => {
      await client.cancelQueries({ queryKey: layoutKey })
      await layouts.reset()
      try {
        client.setQueryData(layoutKey, await bounded(layouts.get()))
      } catch {
        // The old list is gone and the new one unread: unknown, so nothing can be saved over it
        await client.resetQueries({ queryKey: layoutKey })
      }
    },
    onSuccess: () => {
      void inventories(client)
    },
  })

  return { change: save.mutate, reset, saving: useIsMutating({ mutationKey: SAVE }) > 0 }
}
