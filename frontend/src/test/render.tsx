import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, type RenderResult } from "@testing-library/react"
import type { ReactElement } from "react"

import { Toaster } from "@/components/ui/toaster"
import type { LayoutRepository, SymbolRepository } from "@/lib/api/repositories"
import { RepositoryProvider, type Repositories } from "@/lib/api/repository-context"

/** Render with a fresh QueryClient (no retries) and in-memory repositories. */
export function renderWithProviders(
  ui: ReactElement,
  repositories: Partial<Repositories> = {},
): RenderResult & { queryClient: QueryClient } {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const result = render(
    <QueryClientProvider client={queryClient}>
      <RepositoryProvider repositories={{ layouts: fakeLayoutRepository(), ...repositories }}>
        {ui}
        <Toaster />
      </RepositoryProvider>
    </QueryClientProvider>,
  )
  return { ...result, queryClient }
}

/** Every method as an unanswered jest.fn(), so a new one is added here and not in each test. */
export function fakeSymbolRepository(overrides: Partial<SymbolRepository> = {}): SymbolRepository {
  return {
    getAll: jest.fn(),
    getRecommendation: jest.fn(),
    getExplanations: jest.fn(),
    getInventory: jest.fn(),
    getResults: jest.fn(),
    getPrices: jest.fn(),
    getOutcomes: jest.fn(),
    getFilingNews: jest.fn(),
    ...overrides,
  }
}

/** The default layout, unsaved: the page as it is without arranging. */
export function fakeLayoutRepository(overrides: Partial<LayoutRepository> = {}): LayoutRepository {
  return {
    get: async () => ({ blocks: [], is_default: true }),
    save: jest.fn(),
    reset: jest.fn(),
    ...overrides,
  }
}

/** A promise that never settles — keeps a query in its pending state. */
export function pending<T>(): Promise<T> {
  return new Promise<T>(() => undefined)
}
