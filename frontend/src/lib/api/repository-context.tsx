"use client"

import { createContext, useContext, type ReactNode } from "react"

import {
  agentRepository,
  layoutRepository,
  llmRepository,
  outcomeRepository,
  runRepository,
  symbolRepository,
  watchlistRepository,
  type AgentRepository,
  type LayoutRepository,
  type LLMRepository,
  type OutcomeRepository,
  type RunRepository,
  type SymbolRepository,
  type WatchlistRepository,
} from "./repositories"

export interface Repositories {
  symbols: SymbolRepository
  agents: AgentRepository
  runs: RunRepository
  llm: LLMRepository
  watchlist: WatchlistRepository
  outcomes: OutcomeRepository
  layouts: LayoutRepository
}

const defaultRepositories: Repositories = {
  symbols: symbolRepository,
  agents: agentRepository,
  runs: runRepository,
  llm: llmRepository,
  watchlist: watchlistRepository,
  outcomes: outcomeRepository,
  layouts: layoutRepository,
}

const RepositoryContext = createContext<Repositories>(defaultRepositories)

export function RepositoryProvider({
  repositories,
  children,
}: {
  repositories?: Partial<Repositories>
  children: ReactNode
}) {
  return (
    <RepositoryContext.Provider value={{ ...defaultRepositories, ...repositories }}>
      {children}
    </RepositoryContext.Provider>
  )
}

export function useRepositories(): Repositories {
  return useContext(RepositoryContext)
}
