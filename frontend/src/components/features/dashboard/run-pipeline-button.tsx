"use client"

import { Button, type ButtonProps } from "@/components/ui/button"
import { useStartPipelineRun } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"

export function RunPipelineButton({
  symbols,
  variant,
  size,
}: {
  symbols?: string[]
  variant?: ButtonProps["variant"]
  size?: ButtonProps["size"]
}) {
  const { mutate, isPending } = useStartPipelineRun()
  return (
    <Button
      variant={variant}
      size={size}
      onClick={() => mutate({ symbols: symbols ?? null, agents: null, force: false })}
      disabled={isPending}
      aria-busy={isPending}
    >
      {isPending ? he.pipeline.starting : he.pipeline.run}
    </Button>
  )
}
