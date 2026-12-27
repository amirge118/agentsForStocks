"use client"

import { Button } from "@/components/ui/button"
import { useStartPipelineRun } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"

export function RunPipelineButton({ symbols }: { symbols?: string[] }) {
  const { mutate, isPending } = useStartPipelineRun()
  return (
    <Button
      onClick={() => mutate({ symbols: symbols ?? null, agents: null, force: false })}
      disabled={isPending}
    >
      {isPending ? he.pipeline.starting : he.pipeline.run}
    </Button>
  )
}
